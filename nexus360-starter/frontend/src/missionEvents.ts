import {apiResponse, ApiError} from './api';

export type LiveState = 'connecting' | 'live' | 'reconnecting';
export type WatchMission = (id: string, signal: AbortSignal,
  changed: () => Promise<void>, state: (value: LiveState) => void) => Promise<void>;
type Frame = {event: string; id: string; data: string};
type OpenStream = (path: string, init: RequestInit) => Promise<Response>;
type Wait = (milliseconds: number, signal: AbortSignal) => Promise<void>;

export class SseDecoder {
  private buffer = '';
  push(text: string): Frame[] {
    this.buffer = (this.buffer + text).replace(/\r\n/g, '\n');
    if (this.buffer.length > 8192) throw new Error('Event buffer exceeded');
    const frames: Frame[] = [];
    let boundary: number;
    while ((boundary = this.buffer.indexOf('\n\n')) >= 0) {
      const block = this.buffer.slice(0, boundary);
      this.buffer = this.buffer.slice(boundary + 2);
      let event = '', id = '';
      const data: string[] = [];
      for (const line of block.split('\n')) {
        if (line.startsWith(':')) continue;
        const colon = line.indexOf(':');
        const field = colon < 0 ? line : line.slice(0, colon);
        const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '');
        if (field === 'event') event = value;
        else if (field === 'id') id = value;
        else if (field === 'data') data.push(value);
      }
      if (event) frames.push({event, id, data: data.join('\n')});
    }
    return frames;
  }
}

const wait: Wait = (milliseconds, signal) => new Promise((resolve, reject) => {
  if (signal.aborted) {reject(new DOMException('Aborted', 'AbortError'));return;}
  const aborted = () => {clearTimeout(timer);reject(new DOMException('Aborted', 'AbortError'));};
  const timer = setTimeout(() => {signal.removeEventListener('abort', aborted);resolve();}, milliseconds);
  signal.addEventListener('abort', aborted, {once: true});
});

export function missionWatcher(open: OpenStream = apiResponse, pause: Wait = wait): WatchMission {
  return async (id, signal, changed, state) => {
    let lastId = '', failures = 0;
    while (!signal.aborted) {
      const connection = new AbortController();
      const abort = () => connection.abort();
      signal.addEventListener('abort', abort, {once: true});
      let timer = setTimeout(abort, 10000);
      let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;
      let renew = false;
      const connectedAt = Date.now();
      try {
        state(lastId ? 'reconnecting' : 'connecting');
        const response = await open('/super-agent/missions/' + encodeURIComponent(id) + '/events', {
          signal: connection.signal, headers: {Accept: 'text/event-stream', ...(lastId ? {'Last-Event-ID': lastId} : {})},
        });
        clearTimeout(timer);
        if (signal.aborted) return;
        if (response.headers.get('Content-Type')?.split(';')[0].trim() !== 'text/event-stream' || !response.body) {
          throw new Error('Event stream unavailable');
        }
        reader = response.body.getReader();
        const decoder = new TextDecoder('utf-8', {fatal: true});
        const parser = new SseDecoder();
        state('live');
        while (!signal.aborted) {
          timer = setTimeout(abort, 12000);
          const part = await reader.read();
          clearTimeout(timer);
          if (part.done) throw new Error('Event stream ended unexpectedly');
          const frames = parser.push(decoder.decode(part.value, {stream: true}));
          for (const frame of frames) {
            if (frame.event === 'renew' || frame.event === 'reauthenticate') {renew = true;break;}
            if (frame.event === 'access_lost') throw new ApiError(404);
            if (frame.event === 'unavailable') throw new Error('Event service unavailable');
            if (frame.event !== 'mission') continue;
            if (!/^[a-f0-9]{64}$/.test(frame.id)) throw new Error('Invalid event revision');
            const event = JSON.parse(frame.data);
            if (event?.mission_id !== id || !['queued', 'running', 'cancel_requested', 'succeeded', 'failed', 'cancelled'].includes(event.status)) {
              throw new Error('Invalid mission event');
            }
            if (frame.id !== lastId) {await changed();lastId = frame.id;failures = 0;}
            if (['succeeded', 'failed', 'cancelled'].includes(event.status)) return;
          }
          if (renew) {
            // A healthy server rotates after 25 seconds. Repeated immediate
            // control frames must not create an unbounded reconnect loop.
            if (Date.now() - connectedAt >= 1000) failures = 0;
            else if (++failures >= 3) throw new Error('Event renewal is not progressing');
            break;
          }
        }
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof ApiError && [401, 403, 404, 429].includes(error.status)) throw error;
        if (++failures >= 3) throw error;
      } finally {
        clearTimeout(timer);
        signal.removeEventListener('abort', abort);
        connection.abort();
        try {await reader?.cancel();} catch { /* Already closed or aborted. */ }
      }
      if (signal.aborted) return;
      state('reconnecting');
      await pause(renew ? 250 : Math.min(5000, failures * 1000), signal);
    }
  };
}

export const watchMission = missionWatcher();

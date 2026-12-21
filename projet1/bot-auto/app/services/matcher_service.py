def normalize_csv_field(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def build_profile_dict(profile) -> dict:
    return {
        "job_titles": normalize_csv_field(profile.job_titles),
        "skills": normalize_csv_field(profile.skills),
        "locations": [profile.location] if profile.location else [],
        "contract_types": normalize_csv_field(profile.contract_types),
        "experience_level": profile.experience_level or "junior",
        "excluded_keywords": normalize_csv_field(profile.excluded_keywords),
    }


def compute_match_score(job: dict, profile: dict) -> int:
    score = 0

    title = (job.get("title") or "").lower()
    description = (job.get("description") or "").lower()
    location = (job.get("location") or "").lower()
    contract_type = (job.get("contract_type") or "").lower()

    if any(job_title.lower() in title for job_title in profile["job_titles"]):
        score += 25

    matched_skills = [
        skill for skill in profile["skills"]
        if skill.lower() in description or skill.lower() in title
    ]
    score += min(len(matched_skills) * 5, 35)

    if any(loc.lower() in location for loc in profile["locations"]):
        score += 15

    if any(ct.lower() in contract_type for ct in profile["contract_types"]):
        score += 10

    if profile["experience_level"] == "junior":
        if not any(keyword.lower() in description for keyword in profile["excluded_keywords"]):
            score += 10

    if "remote" in description or "télétravail" in description:
        score += 5

    return min(score, 100)
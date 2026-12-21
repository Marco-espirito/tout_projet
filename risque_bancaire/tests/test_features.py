from ml.features import FEATURE_NAMES, generate_training_data, transaction_to_features


def test_feature_vector_has_stable_shape():
    vector = transaction_to_features({"amount": 200, "customer_average": 100})
    assert len(vector) == len(FEATURE_NAMES)
    assert vector[0] == 2


def test_generated_dataset_is_reproducible_and_imbalanced():
    first_x, first_y = generate_training_data(size=500, seed=7)
    second_x, second_y = generate_training_data(size=500, seed=7)
    assert first_x == second_x
    assert first_y == second_y
    assert 0.03 < sum(first_y) / len(first_y) < 0.2


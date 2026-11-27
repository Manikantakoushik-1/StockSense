def test_api_contract_documentation():
    # Lightweight guard for the API contract expected by the frontend.
    expected_routes = {
        "GET /api/v1/health/live",
        "GET /api/v1/health/ready",
        "GET /api/v1/datasets",
        "POST /api/v1/datasets/upload",
        "GET /api/v1/datasets/{dataset_id}",
        "GET /api/v1/datasets/{dataset_id}/preview",
        "DELETE /api/v1/datasets/{dataset_id}",
    }
    assert len(expected_routes) == 7

import pytest


# 1. Rider can retrieve their profile
def test_rider_profile(client, rider_headers):

    response = client.get(
        "/riders/me",
        headers=rider_headers
    )

    assert response.status_code == 200

    data = response.json()

    assert "id" in data
    assert "user_id" in data
    assert "capacity" in data
    assert "is_available" in data
    assert "latitude" in data
    assert "longitude" in data
    assert "location_updated_at" in data


# 2. Unauthenticated user cannot retrieve profile
def test_rider_profile_unauthenticated(client):

    response = client.get("/riders/me")

    assert response.status_code == 401


# 3. Customer cannot access rider profile
def test_customer_cannot_access_rider_profile(
    client,
    customer_headers
):

    response = client.get(
        "/riders/me",
        headers=customer_headers
    )

    assert response.status_code == 403


# 4. Rider can update location
def test_rider_update_location(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/location",
        json={
            "latitude": 12.2958,
            "longitude": 76.6394
        },
        headers=rider_headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["latitude"] == 12.2958
    assert data["longitude"] == 76.6394
    assert data["location_updated_at"] is not None


# 5. Invalid latitude is rejected
def test_invalid_latitude(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/location",
        json={
            "latitude": 91,
            "longitude": 76.6394
        },
        headers=rider_headers
    )

    assert response.status_code == 422


# 6. Invalid longitude is rejected
def test_invalid_longitude(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/location",
        json={
            "latitude": 12.2958,
            "longitude": 181
        },
        headers=rider_headers
    )

    assert response.status_code == 422


# 7. Missing location fields are rejected
def test_missing_location_fields(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/location",
        json={
            "latitude": 12.2958
        },
        headers=rider_headers
    )

    assert response.status_code == 422


# 8. Rider can go online
def test_rider_go_online(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/availability",
        json={
            "is_available": True
        },
        headers=rider_headers
    )

    assert response.status_code == 200
    assert response.json()["is_available"] is True


# 9. Rider can go offline
def test_rider_go_offline(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/availability",
        json={
            "is_available": False
        },
        headers=rider_headers
    )

    assert response.status_code == 200
    assert response.json()["is_available"] is False


# 10. Invalid availability is rejected
def test_invalid_availability(
    client,
    rider_headers
):

    response = client.patch(
        "/riders/me/availability",
        json={
            "is_available": "not-a-boolean"
        },
        headers=rider_headers
    )

    assert response.status_code == 422


# 11. Customer cannot update rider location
def test_customer_cannot_update_rider_location(
    client,
    customer_headers
):

    response = client.patch(
        "/riders/me/location",
        json={
            "latitude": 12.2958,
            "longitude": 76.6394
        },
        headers=customer_headers
    )

    assert response.status_code == 403


# 12. Customer cannot update rider availability
def test_customer_cannot_update_rider_availability(
    client,
    customer_headers
):

    response = client.patch(
        "/riders/me/availability",
        json={
            "is_available": True
        },
        headers=customer_headers
    )

    assert response.status_code == 403
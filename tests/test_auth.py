def test_customer_registration(client):

    response = client.post(
        "/auth/register",
        json={
            "email": "newcustomer@test.example",
            "password": "Customer123",
            "role": "customer"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == "newcustomer@test.example"
    assert data["role"] == "customer"
    assert "password_hash" not in data


def test_duplicate_registration(client, customer):

    response = client.post(
        "/auth/register",
        json=customer
    )

    assert response.status_code == 409


def test_customer_login(client, customer):

    response = client.post(
        "/auth/login",
        json={
            "email": customer["email"],
            "password": customer["password"]
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "customer"


def test_wrong_password(client, customer):

    response = client.post(
        "/auth/login",
        json={
            "email": customer["email"],
            "password": "WrongPassword123"
        }
    )

    assert response.status_code == 401


def test_unauthorized_profile(client):

    response = client.get("/auth/me")

    assert response.status_code == 401


def test_authenticated_profile(client, customer_headers):

    response = client.get(
        "/auth/me",
        headers=customer_headers
    )

    assert response.status_code == 200
    assert response.json()["role"] == "customer"


def test_rider_forbidden_from_customer_endpoint(
    client,
    rider_headers
):

    response = client.get(
        "/auth/customer-only",
        headers=rider_headers
    )

    assert response.status_code == 403


def test_customer_forbidden_from_rider_endpoint(
    client,
    customer_headers
):

    response = client.get(
        "/auth/rider-only",
        headers=customer_headers
    )

    assert response.status_code == 403


def test_public_admin_registration_rejected(client):

    response = client.post(
        "/auth/register",
        json={
            "email": "admin@test.example",
            "password": "Admin12345",
            "role": "admin"
        }
    )

    assert response.status_code == 422
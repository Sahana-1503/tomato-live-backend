import os

import pytest

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import Payment
import app.models

from app.main import app as fastapi_app


load_dotenv()


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is missing in .env"
    )

if "tomato_live_test" not in TEST_DATABASE_URL:
    raise RuntimeError(
        "Tests must use the separate tomato_live_test database"
    )


test_engine = create_engine(TEST_DATABASE_URL)

TestSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    expire_on_commit=False
)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():

    with test_engine.connect() as connection:

        database_name = connection.scalar(
            text("SELECT current_database()")
        )

        if database_name != "tomato_live_test":
            raise RuntimeError(
                "Refusing to reset a non-test database"
            )

    Base.metadata.drop_all(bind=test_engine)

    Base.metadata.create_all(bind=test_engine)

    yield

    Base.metadata.drop_all(bind=test_engine)

    test_engine.dispose()


@pytest.fixture
def db_session(setup_test_database):

    connection = test_engine.connect()

    transaction = connection.begin()

    session = TestSessionLocal(
        bind=connection,
        join_transaction_mode="create_savepoint"
    )

    try:
        yield session

    finally:
        session.close()

        transaction.rollback()

        connection.close()


@pytest.fixture
def client(db_session):

    def override_get_db():
        yield db_session

    fastapi_app.dependency_overrides[get_db] = override_get_db

    try:

        with TestClient(fastapi_app) as test_client:
            yield test_client

    finally:
        fastapi_app.dependency_overrides.pop(
            get_db,
            None
        )


@pytest.fixture
def customer(client):

    credentials = {
        "email": "customer@test.example",
        "password": "Customer123",
        "role": "customer"
    }

    response = client.post(
        "/auth/register",
        json=credentials
    )

    assert response.status_code == 201, response.text

    return credentials


@pytest.fixture
def rider(client):

    credentials = {
        "email": "rider@test.example",
        "password": "Rider12345",
        "role": "rider"
    }

    response = client.post(
        "/auth/register",
        json=credentials
    )

    assert response.status_code == 201, response.text

    return credentials


@pytest.fixture
def customer_headers(client, customer):

    response = client.post(
        "/auth/login",
        json={
            "email": customer["email"],
            "password": customer["password"]
        }
    )

    assert response.status_code == 200, response.text

    token = response.json()["access_token"]

    return {
        "Authorization": f"Bearer {token}"
    }


@pytest.fixture
def rider_headers(client, rider):

    response = client.post(
        "/auth/login",
        json={
            "email": rider["email"],
            "password": rider["password"]
        }
    )

    assert response.status_code == 200, response.text

    token = response.json()["access_token"]

    return {
        "Authorization": f"Bearer {token}"
    }


# Simulate successful payment for tests that require
# an already-paid order before dispatch or acceptance.

@pytest.fixture
def pay_order(db_session):

    def _pay_order(order_id):

        payment = Payment(
            order_id=order_id,
            amount=100.0,
            status="SUCCESS"
        )

        db_session.add(payment)
        db_session.commit()

        return payment

    return _pay_order
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select

from app.models import Order, OrderOffer, Rider, User
from app.security import hash_password
from app.services.offer import create_offer, accept_offer

from tests.conftest import TestSessionLocal


def test_simultaneous_offer_acceptance():

    tag = uuid4().hex

    with TestSessionLocal() as db:

        customer = User(
            email=f"concurrency-{tag}@test.example",
            password_hash=hash_password("Customer123"),
            role="customer"
        )

        rider_user = User(
            email=f"concurrency-rider-{tag}@test.example",
            password_hash=hash_password("Rider12345"),
            role="rider"
        )

        db.add_all([customer, rider_user])
        db.flush()

        rider = Rider(
            user_id=rider_user.id,
            capacity=2,
            is_available=True
        )

        order = Order(
            customer_id=customer.id,
            item_name="Concurrency Pizza",
            quantity=1,
            delivery_address="Mysuru",
            pickup_latitude=12.2958,
            pickup_longitude=76.6394,
            idempotency_key=f"concurrency-{tag}",
            status="READY"
        )

        db.add_all([rider, order])
        db.commit()

        rider_id = rider.id
        order_id = order.id
        customer_id = customer.id
        rider_user_id = rider_user.id

        offer = create_offer(
            db,
            order_id,
            rider_id,
            1.0
        )

        offer_id = offer.id

    barrier = Barrier(2)

    def attempt_accept():

        with TestSessionLocal() as db:

            barrier.wait(timeout=10)

            try:

                result = accept_offer(
                    db,
                    offer_id,
                    rider_id
                )

                return (
                    200,
                    result.status
                )

            except HTTPException as exc:

                db.rollback()

                return (
                    exc.status_code,
                    exc.detail
                )

    try:

        with ThreadPoolExecutor(max_workers=2) as executor:

            futures = [
                executor.submit(attempt_accept)
                for _ in range(2)
            ]

            results = [
                future.result(timeout=20)
                for future in futures
            ]

        print("\nConcurrent results:", results)

        assert sorted(
            result[0] for result in results
        ) == [200, 409]

        with TestSessionLocal() as db:

            saved_order = db.get(Order, order_id)
            saved_offer = db.get(OrderOffer, offer_id)

            assert saved_order.status == "ACCEPTED"
            assert saved_order.rider_id == rider_id
            assert saved_offer.status == "ACCEPTED"

            accepted_count = len(
                db.scalars(
                    select(OrderOffer).where(
                        OrderOffer.order_id == order_id,
                        OrderOffer.status == "ACCEPTED"
                    )
                ).all()
            )

            assert accepted_count == 1

    finally:

        with TestSessionLocal() as db:

            db.execute(
                delete(OrderOffer).where(
                    OrderOffer.order_id == order_id
                )
            )

            db.execute(
                delete(Order).where(
                    Order.id == order_id
                )
            )

            db.execute(
                delete(Rider).where(
                    Rider.id == rider_id
                )
            )

            db.execute(
                delete(User).where(
                    User.id.in_([
                        customer_id,
                        rider_user_id
                    ])
                )
            )

            db.commit()
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException

from sqlalchemy import delete, func, select

from app.models import (
    Order,
    OrderOffer,
    Payment,
    Rider,
    User
)

from app.security import hash_password

from app.services.offer import (
    accept_offer,
    create_offer
)

from tests.conftest import TestSessionLocal


# Create independent committed test data.
# Concurrency tests must use separate DB sessions.

def setup_concurrency_data(
    order_count,
    capacity
):

    suffix = uuid4().hex

    with TestSessionLocal() as db:

        customer = User(
            email=f"customer_{suffix}@test.com",
            password_hash=hash_password("Test12345"),
            role="customer"
        )

        rider_user = User(
            email=f"rider_{suffix}@test.com",
            password_hash=hash_password("Test12345"),
            role="rider"
        )

        db.add_all([customer, rider_user])

        db.flush()

        rider = Rider(
            user_id=rider_user.id,
            capacity=capacity,
            is_available=True
        )

        db.add(rider)

        db.flush()

        orders = []

        for i in range(order_count):

            order = Order(
                customer_id=customer.id,
                item_name="Concurrency Pizza",
                quantity=1,
                delivery_address="Mysuru",
                pickup_latitude=12.3,
                pickup_longitude=76.6,
                idempotency_key=(
                    f"concurrency-{suffix}-{i}"
                ),
                status="READY"
            )

            db.add(order)

            orders.append(order)

        db.flush()

        # Every order must have a successful payment
        # before an offer can be created or accepted.

        for order in orders:

            payment = Payment(
                order_id=order.id,
                amount=100.0,
                status="SUCCESS"
            )

            db.add(payment)

        db.flush()

        data = {
            "customer_id": customer.id,
            "rider_user_id": rider_user.id,
            "rider_id": rider.id,
            "order_ids": [
                order.id
                for order in orders
            ]
        }

        db.commit()

        return data


# Delete child records before parent records.

def cleanup_concurrency_data(data):

    with TestSessionLocal() as db:

        db.execute(
            delete(OrderOffer).where(
                OrderOffer.order_id.in_(
                    data["order_ids"]
                )
            )
        )

        db.execute(
            delete(Payment).where(
                Payment.order_id.in_(
                    data["order_ids"]
                )
            )
        )

        db.execute(
            delete(Order).where(
                Order.id.in_(
                    data["order_ids"]
                )
            )
        )

        db.execute(
            delete(Rider).where(
                Rider.id == data["rider_id"]
            )
        )

        db.execute(
            delete(User).where(
                User.id.in_([
                    data["customer_id"],
                    data["rider_user_id"]
                ])
            )
        )

        db.commit()


# Create offers using the real offer service.

def create_test_offers(data):

    offer_ids = []

    with TestSessionLocal() as db:

        for order_id in data["order_ids"]:

            offer = create_offer(
                db=db,
                order_id=order_id,
                rider_id=data["rider_id"],
                distance_km=1.5
            )

            offer_ids.append(offer.id)

    return offer_ids


# Execute accept requests simultaneously.
# Each thread gets its own database session.

def run_concurrent_acceptance(
    offer_ids,
    rider_id
):

    barrier = Barrier(len(offer_ids))

    def attempt_accept(offer_id):

        with TestSessionLocal() as db:

            barrier.wait(timeout=10)

            try:

                accept_offer(
                    db=db,
                    offer_id=offer_id,
                    rider_id=rider_id
                )

                return 200

            except HTTPException as exc:

                db.rollback()

                return exc.status_code

    with ThreadPoolExecutor(
        max_workers=len(offer_ids)
    ) as executor:

        return list(
            executor.map(
                attempt_accept,
                offer_ids
            )
        )


# Test 1:
# Two simultaneous requests accept the same offer.
# Exactly one request must succeed.

def test_simultaneous_offer_acceptance():

    data = setup_concurrency_data(
        order_count=1,
        capacity=1
    )

    try:

        offer_ids = create_test_offers(data)

        results = run_concurrent_acceptance(
            [offer_ids[0], offer_ids[0]],
            data["rider_id"]
        )

        print("Same offer results:", results)

        assert sorted(results) == [200, 409]

        with TestSessionLocal() as db:

            order = db.get(
                Order,
                data["order_ids"][0]
            )

            offer = db.get(
                OrderOffer,
                offer_ids[0]
            )

            accepted_count = db.scalar(
                select(func.count(OrderOffer.id))
                .select_from(OrderOffer)
                .where(
                    OrderOffer.id == offer_ids[0],
                    OrderOffer.status == "ACCEPTED"
                )
            )

            assert order.status == "ACCEPTED"

            assert order.rider_id == data["rider_id"]

            assert offer.status == "ACCEPTED"

            assert offer.responded_at is not None

            assert accepted_count == 1

    finally:

        cleanup_concurrency_data(data)


# Test 2:
# Two different orders are accepted simultaneously.
# Rider capacity is one.
# Exactly one order must be assigned.

def test_concurrent_acceptance_respects_rider_capacity():

    data = setup_concurrency_data(
        order_count=2,
        capacity=1
    )

    try:

        offer_ids = create_test_offers(data)

        assert len(offer_ids) == 2

        results = run_concurrent_acceptance(
            offer_ids,
            data["rider_id"]
        )

        print("Capacity results:", results)

        assert sorted(results) == [200, 409]

        with TestSessionLocal() as db:

            accepted_orders = db.scalar(
                select(func.count(Order.id))
                .select_from(Order)
                .where(
                    Order.id.in_(
                        data["order_ids"]
                    ),
                    Order.rider_id == data["rider_id"],
                    Order.status == "ACCEPTED"
                )
            )

            accepted_offers = db.scalar(
                select(func.count(OrderOffer.id))
                .select_from(OrderOffer)
                .where(
                    OrderOffer.id.in_(offer_ids),
                    OrderOffer.status == "ACCEPTED"
                )
            )

            pending_offers = db.scalar(
                select(func.count(OrderOffer.id))
                .select_from(OrderOffer)
                .where(
                    OrderOffer.id.in_(offer_ids),
                    OrderOffer.status == "PENDING"
                )
            )

            unassigned_orders = db.scalar(
                select(func.count(Order.id))
                .select_from(Order)
                .where(
                    Order.id.in_(
                        data["order_ids"]
                    ),
                    Order.rider_id.is_(None),
                    Order.status == "READY"
                )
            )

            total_active_orders = db.scalar(
                select(func.count(Order.id))
                .select_from(Order)
                .where(
                    Order.rider_id == data["rider_id"],
                    Order.status.in_(
                        ("ACCEPTED", "PICKED_UP")
                    )
                )
            )

            print("Accepted orders:", accepted_orders)

            print("Accepted offers:", accepted_offers)

            print("Pending offers:", pending_offers)

            print("Unassigned orders:", unassigned_orders)

            print("Total active orders:", total_active_orders)

            assert accepted_orders == 1

            assert accepted_offers == 1

            assert pending_offers == 1

            assert unassigned_orders == 1

            assert total_active_orders == 1

    finally:

        cleanup_concurrency_data(data)
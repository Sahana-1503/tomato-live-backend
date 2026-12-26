import time

from app.services.dispatch_worker import (
    run_dispatch_cycle
)


POLL_INTERVAL_SECONDS = 5


def main():

    print("Tomato dispatch worker started")

    print(
        f"Polling every "
        f"{POLL_INTERVAL_SECONDS} seconds"
    )

    try:

        while True:

            run_dispatch_cycle()

            time.sleep(
                POLL_INTERVAL_SECONDS
            )

    except KeyboardInterrupt:

        print("Dispatch worker stopped")


if __name__ == "__main__":

    main()
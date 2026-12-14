"""Run with the backend environment: python -m app.workers.indexing_worker."""
import argparse
import logging
import time
from sqlalchemy.exc import SQLAlchemyError
from app.services.indexing_service import IndexingService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--once', action='store_true')
    mode.add_argument('--drain', action='store_true')
    parser.add_argument('--reconcile', action='store_true')
    parser.add_argument('--poll', type=float, default=2.)
    args = parser.parse_args()
    if not .1 <= args.poll <= 60:
        parser.error('poll must be between .1 and 60 seconds')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    service = IndexingService()
    if args.reconcile:
        print(service.reconcile(), flush=True)
    try:
        while True:
            try:
                processed = service.process_one()
            except SQLAlchemyError:
                logging.error('Database queue operation failed; will retry after polling interval')
                if args.once or args.drain:
                    return 1
                time.sleep(args.poll)
                continue
            if args.once or (args.drain and not processed):
                return 0
            if not processed:
                time.sleep(args.poll)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())

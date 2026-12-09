"""Keep short-lived download tokens and other query strings out of access logs."""
import logging


class RedactAccessQuery(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) == 5 and isinstance(record.args[2], str):
            args = list(record.args)
            args[2] = args[2].split('?', 1)[0]
            record.args = tuple(args)
        return True


def install_access_log_filter() -> None:
    logger = logging.getLogger('uvicorn.access')
    if not any(isinstance(f, RedactAccessQuery) for f in logger.filters):
        logger.addFilter(RedactAccessQuery())

import logging
import re

_VERIFICATION_PATH = re.compile(
    r"(/api/v1/issued-documents/verify/)[^/?\s]+/"
)


class RedactIssuedDocumentTokenFilter(logging.Filter):
    def filter(self, record):
        original = record.getMessage()
        message = _VERIFICATION_PATH.sub(r"\1[REDACTED]/", original)
        if message != original:
            record.msg = message
            record.args = ()
        return True

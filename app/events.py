import json
import logging

import boto3
import watchtower
from botocore.config import Config
from flask import g, has_request_context

log = logging.getLogger("capture")


class Structured(logging.Formatter):
    def format(self, r):
        return json.dumps(
            {
                "time": self.formatTime(r),
                "level": r.levelname,
                "event": r.getMessage(),
                "request_id": g.get("rid") if has_request_context() else None,
                "status": getattr(r, "status", None),
                "duration_ms": getattr(r, "duration_ms", None),
                "error": r.exc_info[0].__name__ if r.exc_info else None,
            }
        )


def configure(c):
    # Development access logs include raw search strings and account emails.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    log.handlers.clear()
    log.setLevel(c["LOG_LEVEL"])
    log.addHandler(logging.StreamHandler())
    if c["CLOUDWATCH_GROUP"]:
        log.addHandler(
            watchtower.CloudWatchLogHandler(
                log_group_name=c["CLOUDWATCH_GROUP"],
                create_log_group=False,
                boto3_client=boto3.client("logs", region_name=c["AWS_DEFAULT_REGION"]),
            )
        )
    for h in log.handlers:
        h.setFormatter(Structured())


class Notifications:
    def __init__(self, c):
        self.mode = c["NOTIFICATION_BACKEND"]
        self.events = []
        self.max_attempts = int(c.get("NOTIFICATION_MAX_ATTEMPTS", 5))
        self.retry_seconds = int(c.get("NOTIFICATION_RETRY_SECONDS", 30))
        if not 1 <= self.max_attempts <= 20 or not 1 <= self.retry_seconds <= 86400:
            raise ValueError("Invalid notification retry settings")
        if self.mode == "sns":
            self.topic = c["SNS_TOPIC_ARN"]
            if not self.topic.startswith("arn:aws:sns:"):
                raise ValueError("Set SNS_TOPIC_ARN")
            # The worker owns retries. Bound SDK waits well below the claim lease.
            self.sns = boto3.client(
                "sns",
                region_name=c["AWS_DEFAULT_REGION"],
                config=Config(
                    connect_timeout=5,
                    read_timeout=15,
                    retries={"total_max_attempts": 1},
                ),
            )
        elif self.mode not in ("console", "test"):
            raise ValueError("Unknown notification backend")

    def send(self, b, event):
        message = f"booking.{event} {b['id']}"
        log.info(message + " attempt " + self.mode)
        try:
            if self.mode == "sns":
                self.sns.publish(TopicArn=self.topic, Message=message)
                log.info(message + " accepted")
            elif self.mode == "test":
                self.events.append(message)
            else:
                log.info(message + " local")
            return True
        except Exception:
            log.exception(message + " notification.failed")
            return False

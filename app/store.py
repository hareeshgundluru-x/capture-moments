import logging
from datetime import UTC, datetime
from uuid import uuid4

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.configprovider import ConstantProvider
from botocore.exceptions import ClientError
from botocore.session import Session

log = logging.getLogger("capture")


def now():
    return datetime.now(UTC).isoformat()


def uid():
    return uuid4().hex


def encode(item):
    return {k: TypeSerializer().serialize(v) for k, v in item.items()}


def decode(item):
    return {k: TypeDeserializer().deserialize(v) for k, v in item.items()}


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, c):
        endpoint = c["DYNAMODB_ENDPOINT_URL"]
        opts = (
            {
                "endpoint_url": endpoint,
                "aws_access_key_id": "local",
                "aws_secret_access_key": "local",
            }
            if endpoint
            else {}
        )
        session = Session()
        if endpoint:
            session.get_component("config_store").set_config_provider(
                "profile", ConstantProvider(None)
            )
        self.db = boto3.Session(botocore_session=session).client(
            "dynamodb", region_name=c["AWS_DEFAULT_REGION"], **opts
        )
        self.table = c["DYNAMODB_TABLE_PREFIX"] + "_market"

    def init(self):
        def schema(key):
            return [
                {"AttributeName": key, "KeyType": "HASH"},
                {"AttributeName": "created", "KeyType": "RANGE"},
            ]

        try:
            self.db.create_table(
                TableName=self.table,
                BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[
                    {"AttributeName": k, "AttributeType": "S"}
                    for k in ("id", "kind", "created", "client", "artist")
                ],
                KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
                GlobalSecondaryIndexes=[
                    {
                        "IndexName": k + "-index",
                        "KeySchema": schema(k),
                        "Projection": {"ProjectionType": "ALL"},
                    }
                    for k in ("kind", "client", "artist")
                ],
            )
        except self.db.exceptions.ResourceInUseException:
            pass
        self.db.get_waiter("table_exists").wait(
            TableName=self.table, WaiterConfig={"Delay": 1}
        )

    def get(self, key):
        if not key or len(key.encode()) > 2048:
            return {}
        return decode(
            self.db.get_item(
                TableName=self.table, Key=encode({"id": key}), ConsistentRead=True
            ).get("Item", {})
        )

    def query(self, value, key="kind", **options):
        return list(self.iter_rows(value, key, **options))

    def iter_rows(self, value, key="kind", *, fields=(), ascending=False, limit=None):
        args = {
            "TableName": self.table,
            "IndexName": key + "-index",
            "KeyConditionExpression": "#k=:v",
            "ExpressionAttributeNames": {"#k": key},
            "ExpressionAttributeValues": encode({":v": value}),
            "ScanIndexForward": ascending,
        }
        if fields:
            names = {f"#f{i}": field for i, field in enumerate(fields)}
            args["ExpressionAttributeNames"].update(names)
            args["ProjectionExpression"] = ",".join(names)
        if limit:
            args["Limit"] = limit
        while True:
            page = self.db.query(**args)
            yield from map(decode, page["Items"])
            if limit:
                limit -= len(page["Items"])
                if not limit:
                    return
                args["Limit"] = limit
            if not page.get("LastEvaluatedKey"):
                return
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def save(self, *rows, guards=()):
        """Compare and swap entire aggregates, including their reservations."""
        writes = []
        committed = []
        for i, row in enumerate((*rows, *guards)):
            options = {
                "TableName": self.table,
                "ConditionExpression": "attribute_not_exists(id)",
            }
            if "rev" in row:
                options.update(
                    ConditionExpression="rev=:old",
                    ExpressionAttributeValues=encode({":old": row["rev"]}),
                )
            if i >= len(rows):
                writes.append(
                    {"ConditionCheck": dict(options, Key=encode({"id": row["id"]}))}
                )
            else:
                new = {
                    **row,
                    "created": row.get("created", now()),
                    "rev": uid(),
                    "updated": now(),
                }
                committed.append((row, new))
                row = new
                writes.append({"Put": dict(options, Item=encode(row))})
        try:
            self.db.transact_write_items(TransactItems=writes)
            for row, new in committed:
                row.update(new)
        except ClientError as exc:
            log.warning("database." + exc.response["Error"]["Code"])
            reasons = {
                x.get("Code") for x in exc.response.get("CancellationReasons", [])
            }
            if exc.response["Error"][
                "Code"
            ] == "TransactionCanceledException" and reasons <= {
                "None",
                None,
                "ConditionalCheckFailed",
                "TransactionConflict",
            }:
                raise Conflict(
                    "This record changed or already exists. Refresh and try again."
                ) from exc
            raise

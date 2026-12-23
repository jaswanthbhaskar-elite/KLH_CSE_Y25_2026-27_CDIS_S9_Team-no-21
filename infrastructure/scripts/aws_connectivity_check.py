"""Read-only AWS identity and region connectivity check using the active SDK credentials."""

import argparse
import json
import os
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "ap-south-1"))
    args = parser.parse_args()
    try:
        identity = boto3.client("sts", region_name=args.region).get_caller_identity()
        print(json.dumps({"status": "connected", "region": args.region, "account": identity["Account"], "arn": identity["Arn"]}, indent=2))
        return 0
    except (BotoCoreError, ClientError) as exc:
        print(json.dumps({"status": "failed", "region": args.region, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

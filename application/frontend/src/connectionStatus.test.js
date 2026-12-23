import assert from "node:assert/strict";
import test from "node:test";

import {
  connectionStatusLabels,
  getCollectionDisplay,
  getCloudWatchMetricValue,
  getConnectionStatus,
} from "./connectionStatus.js";

test("labels demo responses as Demo Mode", () => {
  assert.equal(connectionStatusLabels[getConnectionStatus("demo")], "Demo Mode");
});

test("labels only confirmed AWS responses as Live AWS", () => {
  assert.equal(connectionStatusLabels[getConnectionStatus("aws")], "Live AWS");
  assert.equal(getConnectionStatus(undefined), "unknown");
  assert.notEqual(connectionStatusLabels[getConnectionStatus(undefined)], "Live AWS");
});

test("provides an explicit offline label for failed requests", () => {
  assert.equal(connectionStatusLabels[getConnectionStatus(null, true)], "Backend Offline");
  assert.notEqual(connectionStatusLabels[getConnectionStatus("demo")], "Backend Offline");
});

test("distinguishes partial and unavailable AWS discovery from a live inventory", () => {
  assert.equal(
    connectionStatusLabels[getConnectionStatus("aws", false, { vpcs: { status: "empty" } })],
    "Live AWS",
  );
  assert.equal(
    connectionStatusLabels[
      getConnectionStatus("aws", false, {
        vpcs: { status: "available" },
        instances: { status: "unavailable" },
      })
    ],
    "Partial AWS Data",
  );
  assert.equal(
    connectionStatusLabels[
      getConnectionStatus("aws", false, {
        vpcs: { status: "unavailable" },
        instances: { status: "unavailable" },
      })
    ],
    "AWS Unavailable",
  );
  assert.equal(
    connectionStatusLabels[
      getConnectionStatus("aws", false, { cloudwatch_metrics: { status: "partial" } })
    ],
    "Partial AWS Data",
  );
});

test("displays successful empty collections as zero and unavailable ones as unknown", () => {
  const data = {
    vpcs: [],
    instances: [],
    discovery: {
      vpcs: { status: "empty" },
      instances: { status: "unavailable" },
    },
  };
  assert.deepEqual(getCollectionDisplay(data, "vpcs", "VPCs"), {
    value: 0,
    message: "No VPCs returned by AWS.",
  });
  assert.deepEqual(getCollectionDisplay(data, "instances", "Instances"), {
    value: "—",
    message: "Instances unavailable from AWS.",
  });
});

test("keeps missing and unavailable metric values distinct from a measured zero", () => {
  assert.equal(getCloudWatchMetricValue({ status: "OK", value: 0 }), "0");
  assert.equal(getCloudWatchMetricValue({ status: "NO_DATA", value: null }), "—");
  assert.equal(getCloudWatchMetricValue({ status: "UNAVAILABLE", value: 12 }), "—");
});

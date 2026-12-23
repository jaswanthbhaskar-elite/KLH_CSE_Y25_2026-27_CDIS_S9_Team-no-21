export function getConnectionStatus(mode, requestFailed = false, discovery = null) {
  if (requestFailed) return "offline";
  if (mode === "demo") return "demo";
  if (mode === "aws") {
    if (!discovery) return "aws";
    const states = Object.values(discovery).map((value) =>
      typeof value === "string" ? value : value?.status,
    );
    const succeeded = states.some((state) => ["available", "empty", "partial"].includes(state));
    if (!succeeded) return "aws-unavailable";
    if (states.some((state) => ["unavailable", "partial"].includes(state))) return "partial";
    return "aws";
  }
  return "unknown";
}

export function getCollectionStatus(data, collection) {
  return data?.discovery?.[collection]?.status || "unavailable";
}

export function getCollectionDisplay(data, collection, label) {
  const status = getCollectionStatus(data, collection);
  if (status === "unavailable") {
    return { value: "—", message: `${label} unavailable from AWS.` };
  }
  const count = data?.[collection]?.length ?? 0;
  if (status === "empty") {
    return { value: 0, message: `No ${label} returned by AWS.` };
  }
  return { value: count, message: `${count} ${label.toLowerCase()} discovered.` };
}

export function getCloudWatchMetricValue(metric) {
  if (metric?.status !== "OK" || !Number.isFinite(metric.value)) return "—";
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(metric.value);
}

export const connectionStatusLabels = {
  connecting: "Connecting",
  demo: "Demo Mode",
  aws: "Live AWS",
  partial: "Partial AWS Data",
  "aws-unavailable": "AWS Unavailable",
  offline: "Backend Offline",
  unknown: "Status Unavailable",
};

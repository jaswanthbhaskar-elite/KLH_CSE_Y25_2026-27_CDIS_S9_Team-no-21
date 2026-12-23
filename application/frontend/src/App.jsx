import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  Boxes,
  Check,
  ChevronDown,
  CircleHelp,
  Cloud,
  Command,
  Cpu,
  Database,
  Globe2,
  LayoutDashboard,
  LoaderCircle,
  Network,
  RefreshCw,
  Server,
  Shield,
  ShieldCheck,
  TriangleAlert,
  Wifi,
} from "lucide-react";
import {
  connectionStatusLabels,
  getCollectionDisplay,
  getCloudWatchMetricValue,
  getCollectionStatus,
  getConnectionStatus,
} from "./connectionStatus.js";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const pages = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "infrastructure", label: "Infrastructure", icon: Boxes },
  { id: "compute", label: "Compute", icon: Cpu },
  { id: "networking", label: "Networking", icon: Network },
  { id: "monitoring", label: "Monitoring", icon: Activity },
  { id: "diagnostics", label: "Diagnostics", icon: ShieldCheck },
];

function formatTime(value) {
  if (!value) return "Not checked";
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(value));
}

function formatCloudWatchTimestamp(value) {
  if (!value) return "—";
  const timestamp = new Date(value);
  if (Number.isNaN(timestamp.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
    timeZoneName: "short",
  }).format(timestamp);
}

function Status({ value, exact = false }) {
  const tone = ["healthy", "pass", "running", "active", "available", "ok"].includes(String(value).toLowerCase())
    ? "good"
    : ["warning", "demo", "unknown", "pending", "empty", "partial", "insufficient_data", "no_data", "unavailable"].includes(String(value).toLowerCase())
      ? "warn"
      : "bad";
  return <span className={`status status-${tone} ${exact ? "status-exact" : ""}`}><span className="status-dot" />{value || "unknown"}</span>;
}

function MetricCard({ label, value, note, icon: Icon, tone = "blue" }) {
  return (
    <article className="metric-card">
      <div className={`metric-icon metric-icon-${tone}`}><Icon size={18} /></div>
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      <div className="metric-note">{note}</div>
    </article>
  );
}

function Panel({ title, subtitle, action, children, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel-header">
        <div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>
        {action}
      </header>
      {children}
    </section>
  );
}

function Empty({ data, resource, label, children = "No infrastructure data found." }) {
  let message = children;
  if (resource) {
    const state = getCollectionStatus(data, resource);
    message = state === "unavailable"
      ? `${label} unavailable from AWS.`
      : state === "partial"
        ? `${label} is partially unavailable from AWS.`
      : state === "empty"
        ? `AWS returned no ${label.toLowerCase()}.`
        : `No ${label.toLowerCase()} found.`;
  }
  return <div className="empty-state"><Cloud size={21} /><span>{message}</span></div>;
}

function SourceNote({ data }) {
  const status = getConnectionStatus(data.mode, false, data.discovery);
  const badgeClass = status === "partial"
    ? "source-partial"
    : status === "aws-unavailable"
      ? "source-unavailable"
      : data.mode === "aws"
        ? "source-aws"
        : "source-demo";
  const label = data.mode === "demo"
    ? "Demo inventory"
    : status === "aws-unavailable"
      ? "AWS inventory unavailable"
      : status === "partial"
        ? "AWS inventory · partial"
        : "Live AWS inventory";
  return (
    <span className={`source-badge ${badgeClass}`}>
      <span />{label}
    </span>
  );
}

function InfrastructureMetrics({ data }) {
  const vpcs = getCollectionDisplay(data, "vpcs", "VPCs");
  const subnets = getCollectionDisplay(data, "subnets", "Subnets");
  const zones = getCollectionDisplay(data, "availability_zones", "Availability zones");
  const groups = getCollectionDisplay(data, "security_groups", "Security groups");
  return (
    <div className="metric-grid">
      <MetricCard label="VPCs discovered" value={vpcs.value} note={vpcs.message} icon={Cloud} />
      <MetricCard label="Subnets discovered" value={subnets.value} note={subnets.message} icon={Network} tone="green" />
      <MetricCard label="Availability zones" value={zones.value} note={zones.message} icon={Globe2} tone="purple" />
      <MetricCard label="Security groups" value={groups.value} note={groups.message} icon={Shield} tone="orange" />
    </div>
  );
}

function AvailabilityFootprint({ data }) {
  const zoneState = getCollectionStatus(data, "availability_zones");
  const zones = data.availability_zones.map((zone) => zone.name).filter(Boolean).sort();
  return (
    <Panel title="Availability zone footprint" subtitle="Availability zones returned by EC2" className="span-two">
      {zoneState === "unavailable" || zoneState === "empty" ? (
        <Empty data={data} resource="availability_zones" label="Availability zones" />
      ) : zones.length ? (
        <div className="zone-grid">
          {zones.map((zone) => {
            const subnets = data.subnets.filter((subnet) => subnet.availability_zone === zone);
            const instances = data.instances.filter((instance) => instance.availability_zone === zone);
            return (
              <article className="zone-card" key={zone}>
                <div className="zone-card-heading"><span className="zone-icon"><Globe2 size={16} /></span><div><strong>{zone}</strong><small>Discovered placement</small></div><span className="placement-tag">Observed</span></div>
                <div className="zone-resources">
                  <span><Network size={13} />{getCollectionStatus(data, "subnets") === "unavailable" ? "—" : subnets.length} subnet{subnets.length === 1 ? "" : "s"}</span>
                  <span><Server size={13} />{getCollectionStatus(data, "instances") === "unavailable" ? "—" : instances.length} instance{instances.length === 1 ? "" : "s"}</span>
                </div>
                <div className="zone-subnets">{subnets.map((subnet) => <span className={`type-badge type-${subnet.type}`} key={subnet.id}>{subnet.name}</span>)}</div>
              </article>
            );
          })}
        </div>
      ) : <Empty data={data} resource="availability_zones" label="Availability zones" />}
    </Panel>
  );
}

function TopologyMap({ data }) {
  return (
    <Panel
      title="Regional topology"
      subtitle="Observed placement only · this map does not represent traffic flow or live health"
      className="span-two topology-panel"
      action={<SourceNote data={data} />}
    >
      {data.vpcs.length ? (
        <div className="topology-map">
          {data.vpcs.map((vpc) => {
            const subnets = data.subnets.filter((subnet) => subnet.vpc_id === vpc.id);
            const zones = [...new Set(subnets.map((subnet) => subnet.availability_zone || "AZ not reported"))].sort();
            return (
              <article className="topology-vpc" key={vpc.id}>
                <header className="topology-vpc-header">
                  <span className="topology-vpc-icon"><Cloud size={17} /></span>
                  <div><small>VIRTUAL PRIVATE CLOUD</small><strong>{vpc.name}</strong></div>
                  <span className="mono">{vpc.cidr}</span>
                  <Status value={vpc.state} />
                </header>
                {zones.length ? (
                  <div className="topology-zones">
                    {zones.map((zone) => (
                      <section className="topology-zone" key={`${vpc.id}-${zone}`}>
                        <div className="topology-zone-heading"><Globe2 size={14} /><strong>{zone}</strong><span>ZONE PLACEMENT</span></div>
                        <div className="topology-subnets">
                          {subnets.filter((subnet) => (subnet.availability_zone || "AZ not reported") === zone).map((subnet) => {
                            const instances = data.instances.filter((instance) => instance.subnet_id === subnet.id);
                            return (
                              <article className={`topology-subnet topology-subnet-${subnet.type}`} key={subnet.id}>
                                <div className="topology-subnet-heading"><Network size={13} /><span>{subnet.type} subnet</span></div>
                                <strong>{subnet.name}</strong>
                                <small>{subnet.id} <span>·</span> {subnet.cidr}</small>
                                {instances.length ? (
                                  <div className="topology-instances">{instances.map((instance) => (
                                    <div className="topology-instance" key={instance.id}>
                                      <Server size={13} /><span>{instance.name}</span><small>{instance.type}</small><Status value={instance.state} />
                                    </div>
                                  ))}</div>
                                ) : getCollectionStatus(data, "instances") === "unavailable"
                                  ? <div className="topology-empty-instance">EC2 instance placement is unavailable.</div>
                                  : <div className="topology-empty-instance">No EC2 instance placement observed</div>}
                              </article>
                            );
                          })}
                        </div>
                      </section>
                    ))}
                  </div>
                    ) : getCollectionStatus(data, "subnets") === "unavailable"
                      ? <div className="topology-unmapped">Subnet placement is unavailable.</div>
                      : <div className="topology-unmapped">No subnet placement is associated with this VPC in the returned inventory.</div>}
                    <div className="topology-vpc-foot"><span>{getCollectionStatus(data, "subnets") === "unavailable" ? "—" : subnets.length} subnet{subnets.length === 1 ? "" : "s"} observed</span><span>{getCollectionStatus(data, "subnets") === "unavailable" ? "—" : zones.length} zone{zones.length === 1 ? "" : "s"} represented</span></div>
              </article>
            );
          })}
          {data.load_balancers.length > 0 && (
            <div className="topology-external-inventory">
              <span className="topology-external-icon"><Globe2 size={15} /></span>
              <div><strong>Load balancer inventory</strong><small>Shown separately; target-to-subnet paths are not inferred</small></div>
              <div className="topology-lb-tags">{data.load_balancers.map((lb) => <span key={lb.name}>{lb.name} <Status value={lb.state} /></span>)}</div>
            </div>
          )}
        </div>
      ) : <Empty data={data} resource="vpcs" label="VPC topology" />}
      <div className="topology-legend"><span><i className="legend-public" />Public subnet</span><span><i className="legend-private" />Private subnet</span><span><Server size={12} />EC2 placement reported in inventory</span></div>
    </Panel>
  );
}

function Overview({ data }) {
  const running = getCollectionStatus(data, "instances") === "unavailable"
    ? "—"
    : data.instances.filter((instance) => instance.state === "running").length;
  const healthyTargets = getCollectionStatus(data, "target_health") === "unavailable"
    ? "—"
    : data.load_balancers.reduce((total, lb) => total + (lb.healthy_targets || 0), 0);
  const desired = getCollectionStatus(data, "auto_scaling_groups") === "unavailable"
    ? "—"
    : data.auto_scaling_groups.reduce((total, group) => total + group.desired, 0);
  return (
    <>
      <div className="overview-banner">
        <div className="overview-banner-copy">
          <div className="eyebrow"><span className="eyebrow-line" />YOUR CLOUD, AT A GLANCE</div>
          <h2>Infrastructure, made observable.</h2>
          <p>Review resource inventory and point-in-time checks for this region.</p>
        </div>
        <div className="overview-banner-state"><SourceNote data={data} /><span>{data.last_successful_at ? `Last successful refresh ${formatTime(data.last_successful_at)}` : "No successful full inventory refresh yet"}</span></div>
        <div className="banner-orbit banner-orbit-one" /><div className="banner-orbit banner-orbit-two" />
        <div className="banner-cloud"><Cloud size={70} strokeWidth={1} /></div>
      </div>
      <div className="metric-grid">
        <MetricCard label="VPCs discovered" value={getCollectionDisplay(data, "vpcs", "VPCs").value} note={getCollectionDisplay(data, "vpcs", "VPCs").message} icon={Cloud} />
        <MetricCard label="Running instances" value={running} note={getCollectionStatus(data, "instances") === "unavailable" ? "Instance inventory unavailable" : `${data.instances.length} total in this region`} icon={Server} tone="green" />
        <MetricCard label="Healthy targets" value={healthyTargets} note={getCollectionStatus(data, "target_health") === "unavailable" ? "Target health unavailable" : "Reported by load balancers"} icon={Activity} tone="purple" />
        <MetricCard label="Desired capacity" value={desired} note={getCollectionStatus(data, "auto_scaling_groups") === "unavailable" ? "Auto Scaling inventory unavailable" : "Across Auto Scaling groups"} icon={Boxes} tone="orange" />
      </div>
      <div className="content-grid">
        <TopologyMap data={data} />
        <Panel title="Infrastructure overview" subtitle="Resources visible in this region">
          <div className="table-wrap">
            <table><thead><tr><th>VPC</th><th>CIDR</th><th>State</th></tr></thead>
              <tbody>{data.vpcs.map((vpc) => <tr key={vpc.id}><td><strong>{vpc.name}</strong><small>{vpc.id}</small></td><td className="mono">{vpc.cidr}</td><td><Status value={vpc.state} /></td></tr>)}</tbody>
            </table>
            {!data.vpcs.length && <Empty data={data} resource="vpcs" label="VPCs" />}
          </div>
        </Panel>
        <Panel title="Compute at a glance" subtitle="Instance state and placement">
          <div className="resource-list">{data.instances.slice(0, 4).map((instance) => <div className="resource-row" key={instance.id}>
            <div className="resource-avatar"><Server size={16} /></div><div className="resource-main"><strong>{instance.name}</strong><small>{instance.id} · {instance.type} · {instance.availability_zone || "AZ unknown"}</small></div><Status value={instance.state} />
          </div>)}{!data.instances.length && <Empty data={data} resource="instances" label="EC2 instances" />}</div>
        </Panel>
        <Panel title="Recovery capabilities" subtitle="Future-ready product areas">
          <div className="capability-list">
            <div className="capability-row"><span className="capability-icon"><Globe2 size={15} /></span><div><strong>Multi-AZ monitoring</strong><small>Availability-zone signals and comparisons</small></div><span className="planned-pill">Planned</span></div>
            <div className="capability-row"><span className="capability-icon"><Database size={15} /></span><div><strong>Backup monitoring</strong><small>Backup coverage and freshness visibility</small></div><span className="planned-pill">Planned</span></div>
            <div className="capability-row"><span className="capability-icon"><ShieldCheck size={15} /></span><div><strong>Disaster recovery</strong><small>Recovery readiness and guided workflows</small></div><span className="planned-pill">Planned</span></div>
          </div>
        </Panel>
      </div>
    </>
  );
}

function Infrastructure({ data }) {
  return (
    <>
      <InfrastructureMetrics data={data} />
      <div className="content-grid">
        <Panel title="VPC inventory" subtitle="Virtual private clouds in the selected region" className="span-two">
          <div className="table-wrap"><table><thead><tr><th>VPC</th><th>Network range</th><th>State</th><th>Region</th></tr></thead>
            <tbody>{data.vpcs.map((vpc) => <tr key={vpc.id}><td><strong>{vpc.name}</strong><small>{vpc.id}</small></td><td className="mono">{vpc.cidr}</td><td><Status value={vpc.state} /></td><td>{data.region}</td></tr>)}</tbody>
          </table>{!data.vpcs.length && <Empty data={data} resource="vpcs" label="VPCs" />}</div>
        </Panel>
        <AvailabilityFootprint data={data} />
        <Panel title="Subnet inventory" subtitle="Discovered subnets and network placement" className="span-two">
          <div className="table-wrap"><table><thead><tr><th>Subnet</th><th>Type</th><th>CIDR</th><th>Availability zone</th><th>VPC</th></tr></thead>
            <tbody>{data.subnets.map((subnet) => <tr key={subnet.id}><td><strong>{subnet.name}</strong><small>{subnet.id}</small></td><td><span className={`type-badge type-${subnet.type}`}>{subnet.type}</span></td><td className="mono">{subnet.cidr}</td><td>{subnet.availability_zone || "—"}</td><td className="mono">{subnet.vpc_id}</td></tr>)}</tbody>
          </table>{!data.subnets.length && <Empty data={data} resource="subnets" label="Subnets" />}</div>
        </Panel>
      </div>
    </>
  );
}

function Compute({ data }) {
  return (
    <div className="content-grid">
      <Panel title="EC2 instances" subtitle={getCollectionDisplay(data, "instances", "EC2 instances").message} className="span-two">
        <div className="table-wrap"><table><thead><tr><th>Instance</th><th>Type</th><th>State</th><th>Availability zone</th><th>Private IP</th></tr></thead>
          <tbody>{data.instances.map((item) => <tr key={item.id}><td><strong>{item.name}</strong><small>{item.id}</small></td><td>{item.type}</td><td><Status value={item.state} /></td><td>{item.availability_zone || "—"}</td><td className="mono">{item.private_ip || "—"}</td></tr>)}</tbody>
        </table>{!data.instances.length && <Empty data={data} resource="instances" label="EC2 instances" />}</div>
      </Panel>
      <Panel title="Auto Scaling groups" subtitle="Configured capacity and instance membership">
        {data.auto_scaling_groups.length ? <div className="asg-list">{data.auto_scaling_groups.map((group) => {
            const desiredPercent = group.max > 0 ? Math.min((group.desired / group.max) * 100, 100) : 0;
            return (
              <article className="asg-card" key={group.name}>
                <header className="asg-card-header"><span className="asg-icon"><Boxes size={16} /></span><div><strong>{group.name}</strong><small>{group.instance_count} instance member{group.instance_count === 1 ? "" : "s"}</small></div></header>
                <div className="asg-capacity-stats"><div><span>MINIMUM</span><strong>{group.min}</strong></div><div className="asg-desired"><span>DESIRED</span><strong>{group.desired}</strong></div><div><span>MAXIMUM</span><strong>{group.max}</strong></div></div>
                <div className="asg-capacity-track" role="img" aria-label={`${group.desired} desired of ${group.max} maximum capacity`}><span style={{ width: `${desiredPercent}%` }} /></div>
                <div className="asg-capacity-caption"><span>Configured target</span><small>{group.desired} of {group.max} maximum instances</small></div>
              </article>
            );
          })}</div> : <Empty data={data} resource="auto_scaling_groups" label="Auto Scaling groups" />}
      </Panel>
      <Panel title="Load balancers" subtitle="Reported state and target health">
        <div className="resource-list">{data.load_balancers.map((lb) => <div className="lb-card" key={lb.name}>
          <div className="resource-row"><div className="resource-avatar purple"><Globe2 size={16} /></div><div className="resource-main"><strong>{lb.name}</strong><small>{lb.scheme} · {lb.availability_zones.length} AZs</small></div><Status value={lb.state} /></div>
          <div className="lb-meta"><span>Healthy targets</span><strong>{lb.healthy_targets ?? "—"}</strong></div><div className="dns-value">{lb.dns_name}</div>
        </div>)}{!data.load_balancers.length && <Empty data={data} resource="load_balancers" label="Load balancers" />}</div>
      </Panel>
    </div>
  );
}

function Networking({ data }) {
  const primaryVpc = data.vpcs[0];
  return (
    <>
      <div className="metric-grid compact-grid">
        <MetricCard label="VPC CIDR" value={primaryVpc?.cidr || "—"} note={primaryVpc?.id || (getCollectionStatus(data, "vpcs") === "unavailable" ? "VPC discovery unavailable" : "No VPC returned")} icon={Cloud} />
        <MetricCard label="Subnets" value={getCollectionDisplay(data, "subnets", "Subnets").value} note={getCollectionDisplay(data, "subnets", "Subnets").message} icon={Network} tone="green" />
        <MetricCard label="Availability zones" value={getCollectionDisplay(data, "availability_zones", "Availability zones").value} note={getCollectionDisplay(data, "availability_zones", "Availability zones").message} icon={Globe2} tone="purple" />
        <MetricCard label="Security groups" value={getCollectionDisplay(data, "security_groups", "Security groups").value} note={getCollectionDisplay(data, "security_groups", "Security groups").message} icon={Shield} tone="orange" />
      </div>
      <div className="content-grid">
        <Panel title="Subnet map" subtitle="Subnet type, CIDR, and Availability Zone" className="span-two">
          <div className="table-wrap"><table><thead><tr><th>Subnet</th><th>Type</th><th>CIDR</th><th>Availability zone</th></tr></thead>
            <tbody>{data.subnets.map((subnet) => <tr key={subnet.id}><td><strong>{subnet.name}</strong><small>{subnet.id}</small></td><td><span className={`type-badge type-${subnet.type}`}>{subnet.type}</span></td><td className="mono">{subnet.cidr}</td><td>{subnet.availability_zone || "—"}</td></tr>)}</tbody>
          </table>{!data.subnets.length && <Empty data={data} resource="subnets" label="Subnets" />}</div>
        </Panel>
        <Panel title="Network boundaries" subtitle="Inbound rules as reported by EC2">
          <div className="resource-list">{data.security_groups.map((group) => <div className="security-card" key={group.id}>
            <div className="security-head"><Shield size={15} /><strong>{group.name}</strong><span className="mono">{group.id}</span></div>
            <p>{group.description}</p>
            <div className="rule-list"><strong>Ingress</strong>{group.ingress_rules.length ? group.ingress_rules.map((rule, index) => <span className="rule-chip" key={`${group.id}-ingress-${index}`}>{rule.IpProtocol === "-1" ? "All traffic" : `${rule.IpProtocol.toUpperCase()} ${rule.FromPort ?? ""}${rule.ToPort !== rule.FromPort ? `-${rule.ToPort}` : ""}`}</span>) : <span className="rule-chip">No ingress rules</span>}</div>
            <div className="rule-list"><strong>Egress</strong>{group.egress_rules.length ? group.egress_rules.map((rule, index) => <span className="rule-chip" key={`${group.id}-egress-${index}`}>{rule.IpProtocol === "-1" ? "All traffic" : `${rule.IpProtocol.toUpperCase()} ${rule.FromPort ?? ""}${rule.ToPort !== rule.FromPort ? `-${rule.ToPort}` : ""}`}</span>) : <span className="rule-chip">No egress rules</span>}</div>
          </div>)}{!data.security_groups.length && <Empty data={data} resource="security_groups" label="Security groups" />}</div>
        </Panel>
        <Panel title="Route tables" subtitle="Routes and subnet associations">
          {data.route_tables.length ? <div className="resource-list">{data.route_tables.map((table) => (
            <div className="security-card" key={table.id}>
              <div className="security-head"><Network size={15} /><strong>{table.id}</strong><span className="mono">{table.vpc_id}</span></div>
              <p>{table.is_main ? "Main route table" : `${table.associations.filter((association) => association.subnet_id).length} subnet association(s)`}</p>
              <div className="rule-list">{table.routes.map((route, index) => (
                <span className="rule-chip" key={`${table.id}-${index}`}>{route.destination} → {route.target} ({route.state})</span>
              ))}</div>
            </div>
          ))}</div> : <Empty data={data} resource="route_tables" label="Route tables" />}
        </Panel>
      </div>
    </>
  );
}

function Monitoring({ data }) {
  const checks = data.diagnostics?.checks || [];
  const awsStatus = getConnectionStatus(data.mode, false, data.discovery);
  const cloudwatch = data.cloudwatch || { alarms: [], metrics: [], errors: [] };
  const alarmStatus = getCollectionStatus(data, "cloudwatch_alarms");
  const metricStatus = getCollectionStatus(data, "cloudwatch_metrics");
  return (
    <div className="content-grid">
      <Panel title="Latest infrastructure snapshot" subtitle={`Point-in-time results · last successful refresh ${formatTime(data.last_successful_at)}`} className="span-two">
        <div className="activity-list">{checks.map((check) => <div className="activity-row" key={check.name}>
          <div className={`activity-icon ${["healthy", "pass"].includes(check.status) ? "activity-good" : "activity-warn"}`}>{["healthy", "pass"].includes(check.status) ? <Check size={16} /> : <TriangleAlert size={16} />}</div>
          <div className="resource-main"><strong>{check.name}</strong><small>{check.detail}</small></div><Status value={check.status} /><time>{formatTime(data.checked_at)}</time>
        </div>)}</div>
      </Panel>
      <Panel title="Inventory summary" subtitle="Current API response">
        <div className="health-summary"><div className={`health-ring ${data.errors.length ? "health-ring-warn" : ""}`}><span>{data.errors.length ? "!" : "OK"}</span></div>
          <div><strong>{data.errors.length ? "Inventory needs attention" : data.mode === "demo" ? "Demo inventory" : awsStatus === "aws-unavailable" ? "AWS inventory unavailable" : "Inventory retrieved"}</strong><p>{data.errors.length ? "Some AWS inventory requests failed; unavailable collections are not counted as zero." : "This is a point-in-time resource listing, not continuous monitoring."}</p></div>
        </div>
        {data.errors.map((error) => <div className="inline-error" key={error}><TriangleAlert size={15} />{error}</div>)}
      </Panel>
      <Panel title="Data provenance" subtitle="Source and connection details">
        <div className="source-card"><div className="source-icon"><Command size={17} /></div><div><strong>{data.mode === "demo" ? "Explicit demo data" : awsStatus === "aws-unavailable" ? "AWS unavailable" : awsStatus === "partial" ? "Partial AWS API inventory" : "AWS API inventory"}</strong><small>Region: {data.region}</small></div><Status value={data.mode === "demo" ? "demo" : awsStatus} /></div>
        <p className="panel-footnote">In AWS mode, values are read from AWS APIs. In demo mode, the backend supplies sample inventory. No credentials are sent to the browser.</p>
      </Panel>
      <Panel title="CloudWatch alarm inventory" subtitle="Metric and composite alarms returned by CloudWatch" action={<Status value={alarmStatus.toUpperCase()} exact />}>
        {cloudwatch.alarms.length ? <div className="table-wrap">
          <table>
            <thead><tr><th>Alarm</th><th>Metric</th><th>State</th><th>State updated (UTC)</th></tr></thead>
            <tbody>{cloudwatch.alarms.map((alarm) => <tr key={alarm.name}>
              <td><strong>{alarm.name}</strong><small>{alarm.description || "No description"}</small></td>
              <td><strong>{alarm.metric_name || "Composite / expression"}</strong><small>{alarm.namespace || "—"}</small></td>
              <td><Status value={alarm.state} exact />{alarm.error && <small>{alarm.error}</small>}</td>
              <td>{formatCloudWatchTimestamp(alarm.updated_at)}</td>
            </tr>)}</tbody>
          </table>
        </div> : data.mode === "demo"
          ? <Empty>CloudWatch is not queried in demo mode.</Empty>
          : <Empty data={data} resource="cloudwatch_alarms" label="CloudWatch alarms" />}
        {data.discovery.cloudwatch_alarms.error && <div className="inline-error">{data.discovery.cloudwatch_alarms.error}</div>}
      </Panel>
      <Panel title="EC2 CloudWatch metrics" subtitle="Latest returned datapoint within the past hour · timestamps shown in UTC" action={<Status value={metricStatus.toUpperCase()} exact />} className="span-two">
        {cloudwatch.metrics.length ? <div className="table-wrap">
          <table>
            <thead><tr><th>EC2 instance</th><th>Metric</th><th>Value</th><th>Timestamp (UTC)</th><th>Unit</th><th>Collection state</th></tr></thead>
            <tbody>{cloudwatch.metrics.map((metric) => <tr key={`${metric.instance_id}-${metric.metric_name}`}>
              <td><strong>{metric.instance_name}</strong><small className="mono">{metric.instance_id}</small></td>
              <td>{metric.metric_name}</td>
              <td><strong>{getCloudWatchMetricValue(metric)}</strong>{metric.error && <small>{metric.error}</small>}</td>
              <td>{formatCloudWatchTimestamp(metric.timestamp)}</td>
              <td>{metric.unit}</td>
              <td><Status value={metric.status} exact /></td>
            </tr>)}</tbody>
          </table>
        </div> : data.mode === "demo"
          ? <Empty>CloudWatch is not queried in demo mode.</Empty>
          : metricStatus === "empty" && data.discovery.cloudwatch_metrics.reason
            ? <Empty>{data.discovery.cloudwatch_metrics.reason}</Empty>
            : <Empty data={data} resource="cloudwatch_metrics" label="CloudWatch EC2 metrics" />}
        {data.discovery.cloudwatch_metrics.error && <div className="inline-error">{data.discovery.cloudwatch_metrics.error}</div>}
      </Panel>
      <Panel title="S3 backup telemetry" subtitle="No S3 health signal is configured">
        <div className="source-card"><div className="source-icon"><Database size={17} /></div><div><strong>S3 monitoring not available</strong><small>This phase does not collect S3 backup metrics.</small></div><Status value="NO_DATA" exact /></div>
        <p className="panel-footnote">No S3 failure is inferred from missing monitoring data.</p>
      </Panel>
    </div>
  );
}

function Diagnostics({ diagnostics, data }) {
  return (
    <div className="content-grid">
      <Panel title="Connectivity diagnostics" subtitle="Backend self-checks from the latest API response" className="span-two">
        <div className="diagnostic-intro"><span className="diagnostic-symbol"><Wifi size={18} /></span><div><strong>Point-in-time checks</strong><p>These checks describe API reachability and inventory discovery. They are not continuous probes of your application or network.</p></div><SourceNote data={data} /></div>
        <div className="check-list">{diagnostics.map((check) => <div className="check-row" key={check.name}>
          <div className={`check-icon check-${check.status}`}>{check.status === "pass" ? <Check size={14} /> : <TriangleAlert size={14} />}</div>
          <div className="resource-main"><strong>{check.name}</strong><small>{check.detail}</small></div><Status value={check.status} />
        </div>)}</div>
        {!diagnostics.length && <Empty>No diagnostics were returned by the backend.</Empty>}
        <p className="panel-footnote">For DNS, TCP, HTTP, and application health probes, run <code>infrastructure/scripts/network_diagnostics.py</code> from a host with network access.</p>
      </Panel>
      <Panel title="Signal boundaries" subtitle="What this dashboard currently reports">
        <div className="capability-list">
          <div className="capability-row"><span className="capability-icon"><Check size={15} /></span><div><strong>Resource inventory</strong><small>Point-in-time API response</small></div><span className="available-pill">Available</span></div>
          <div className="capability-row"><span className="capability-icon"><Database size={15} /></span><div><strong>Backup freshness</strong><small>Not connected to backup services</small></div><span className="planned-pill">Planned</span></div>
          <div className="capability-row"><span className="capability-icon"><ShieldCheck size={15} /></span><div><strong>Recovery verification</strong><small>No recovery actions are run</small></div><span className="planned-pill">Planned</span></div>
        </div>
      </Panel>
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState("overview");
  const [data, setData] = useState(null);
  const [diagnostics, setDiagnostics] = useState([]);
  const [connectionStatus, setConnectionStatus] = useState("connecting");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const refreshInProgress = useRef(false);

  const refresh = useCallback(async () => {
    if (refreshInProgress.current) return;
    refreshInProgress.current = true;
    setLoading(true);
    setError("");
    try {
      const dashboardResponse = await fetch(`${API_BASE}/api/dashboard`);
      if (!dashboardResponse.ok) throw new Error("Dashboard API returned an unsuccessful response.");
      const dashboardData = await dashboardResponse.json();
      setData(dashboardData);
      setDiagnostics(dashboardData.diagnostics?.checks || []);
      setConnectionStatus(getConnectionStatus(dashboardData.mode, false, dashboardData.discovery));
    } catch (requestError) {
      setError(requestError.message || "Unable to reach the dashboard backend.");
      setConnectionStatus(getConnectionStatus(null, true));
    } finally {
      setLoading(false);
      refreshInProgress.current = false;
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const currentPage = pages.find((item) => item.id === page);
  const pageContent = data && ({
    overview: <Overview data={data} />,
    infrastructure: <Infrastructure data={data} />,
    compute: <Compute data={data} />,
    networking: <Networking data={data} />,
    monitoring: <Monitoring data={data} />,
    diagnostics: <Diagnostics diagnostics={diagnostics} data={data} />,
  })[page];
  const descriptions = {
    overview: "A confident, at-a-glance view of your cloud environment.",
    infrastructure: "Explore network foundations and resource placement.",
    compute: "Review instances, scaling capacity, and load balancer inventory.",
    networking: "Inspect subnets, network boundaries, and connectivity.",
    monitoring: "Review the latest inventory snapshot and reported status.",
    diagnostics: "Understand API reachability and discovery diagnostics.",
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" onClick={() => setPage("overview")} aria-label="Northstar overview">
          <div className="brand-mark"><Cloud size={19} /></div><div><strong>Northstar</strong><small>Recovery control plane</small></div>
        </a>
        <div className="workspace-label">WORKSPACE</div>
        <div className="workspace-select"><span className="workspace-dot" />Cloud operations <ChevronDown size={15} /></div>
        <div className="nav-label">CLOUD PLATFORM</div>
        <nav aria-label="Cloud platform navigation">{pages.map(({ id, label, icon: Icon }) => <button key={id} className={`nav-item ${page === id ? "nav-active" : ""}`} onClick={() => setPage(id)} aria-label={label} aria-current={page === id ? "page" : undefined}><Icon size={17} /><span>{label}</span></button>)}</nav>
        <div className="sidebar-bottom">
          <div className="sidebar-aws"><div className="aws-icon"><Cloud size={15} /></div><div><strong>{!data ? "Connecting" : data.mode === "demo" ? "Demo inventory" : connectionStatus === "aws-unavailable" ? "AWS unavailable" : connectionStatus === "partial" ? "Partial AWS inventory" : "AWS inventory"}</strong><small>{data?.mode === "demo" ? "Explicit demo mode" : "Read-only AWS API source"}</small></div><span className={`connected-dot ${["offline", "aws-unavailable"].includes(connectionStatus) ? "connection-offline" : connectionStatus === "partial" ? "connection-partial" : ""}`} /></div>
          <button className="help-link" type="button"><CircleHelp size={16} />Read-only console</button>
          <div className="profile"><div className="avatar">DR</div><div><strong>Cloud Recovery</strong><small>Infrastructure workspace</small></div><ChevronDown size={15} /></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Cloud platform</span><span className="crumb-slash">/</span><strong>{currentPage?.label}</strong></div>
          <div className="topbar-actions"><div className="region-pill"><Globe2 size={15} /><span>{data?.region || "—"}</span></div>
            <div className={`mode-pill mode-${connectionStatus}`} role="status" aria-live="polite">
              <span />{connectionStatusLabels[connectionStatus]}
            </div>
            <button className="icon-button" onClick={refresh} aria-label="Refresh dashboard" title="Refresh"><RefreshCw size={16} className={loading ? "spin" : ""} /></button>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line" />CLOUD OPERATIONS</div><h1>{currentPage?.label}</h1><p>{descriptions[page]}</p></div>
            <div className="heading-status"><span className={`status-indicator ${["offline", "aws-unavailable"].includes(connectionStatus) ? "status-indicator-offline" : ""}`} /><span>{data?.last_successful_at ? `Last successful ${formatTime(data.last_successful_at)}` : "No successful AWS refresh"}</span></div>
          </section>

          {error && <div className="error-banner" role="alert"><TriangleAlert size={17} /><span>{error} Check that the backend is running at {API_BASE}.</span><button onClick={refresh}>Retry</button></div>}
          {loading && !data ? <div className="loading-state"><LoaderCircle className="spin" size={24} /><span>Loading infrastructure inventory…</span></div> : null}
          {!loading && !data && !error ? <div className="loading-state"><Wifi size={24} /><span>No inventory available.</span></div> : null}
          {data && pageContent}
          {data && data.errors.length > 0 && <div className="warning-banner"><TriangleAlert size={16} /><span>AWS inventory is incomplete. Review backend permissions and the Monitoring page for details.</span></div>}
          {data && <footer className="page-footer"><span>Northstar Cloud Recovery Console <span className="footer-dot">·</span> Read-only inventory</span><span>{data.mode === "demo" ? "Explicit demo data" : "AWS API inventory"} <span className="footer-dot">·</span> {data.region}</span></footer>}
        </div>
      </main>
    </div>
  );
}

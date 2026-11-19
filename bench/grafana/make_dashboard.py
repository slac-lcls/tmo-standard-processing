#!/usr/bin/env python3
"""Generate the tmo_preproc Grafana dashboard (Grafana v2 schema, as exported from v13).
Edit the PANELS list and rerun, then import the JSON on pswww Grafana via Dashboards > New > Import.
The gauges it reads come from tab.py when the config sets PSDSKwargs = {"monitor": True}
(bench/bench_config.py: BENCH_MONITOR=1). DS is the pswww Prometheus data source."""
import json, sys
DS = {"name": "afjrx1j1815vkf"}          # the new Prometheus data source (from the exported copy)
TITLE = "TMO preprocessing rate (tmo_preproc)"
UID = "tmo-preproc"

def q(expr, legend, ref):
    return {"kind": "PanelQuery", "spec": {"query": {"kind": "DataQuery", "group": "prometheus", "version": "v0",
            "datasource": DS, "spec": {"editorMode": "code", "expr": expr, "legendFormat": legend, "range": True, "instant": False}},
            "refId": ref, "hidden": False}}

def timeseries(unit, log=False, stacked=False, legend="list", calcs=None, show_legend=True, points=False, tooltip="single", fill=0):
    return {"kind": "VizConfig", "group": "timeseries", "version": "13.3.1", "spec": {
        "options": {"legend": {"calcs": calcs or [], "displayMode": legend, "placement": "right" if legend == "table" else "bottom", "showLegend": show_legend},
                    "tooltip": {"hideZeros": False, "mode": tooltip, "sort": "none"}},
        "fieldConfig": {"defaults": {"unit": unit, "color": {"mode": "palette-classic"},
            "thresholds": {"mode": "absolute", "steps": [{"value": 0, "color": "green"}]},
            "custom": {"drawStyle": "points" if points else "line", "lineWidth": 1, "pointSize": 3 if points else 4, "showPoints": "auto",
                       "fillOpacity": fill, "gradientMode": "none", "lineInterpolation": "linear", "spanNulls": False, "insertNulls": False,
                       "axisPlacement": "auto", "axisLabel": "", "axisBorderShow": False, "axisCenteredZero": False, "axisColorMode": "text",
                       "barAlignment": 0, "barWidthFactor": 0.6, "showValues": False,
                       "scaleDistribution": {"type": "log", "log": 10} if log else {"type": "linear"},
                       "stacking": {"group": "A", "mode": "normal" if stacked else "none"},
                       "hideFrom": {"legend": False, "tooltip": False, "viz": False}, "thresholdsStyle": {"mode": "off"}}},
            "overrides": []}}}

def stat(unit):
    return {"kind": "VizConfig", "group": "stat", "version": "13.3.1", "spec": {
        "options": {"colorMode": "value", "graphMode": "area", "justifyMode": "auto", "orientation": "auto", "percentChangeColorMode": "standard",
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "showPercentChange": False, "textMode": "auto", "wideLayout": True},
        "fieldConfig": {"defaults": {"unit": unit, "color": {"mode": "thresholds"},
            "thresholds": {"mode": "absolute", "steps": [{"value": 0, "color": "semi-dark-orange"}]}}, "overrides": []}}}

def bargauge(unit):
    return {"kind": "VizConfig", "group": "bargauge", "version": "13.3.1", "spec": {
        "options": {"displayMode": "basic", "orientation": "horizontal", "namePlacement": "auto", "showUnfilled": True, "sizing": "auto",
                    "valueMode": "text", "textMode": "auto", "minVizHeight": 16, "minVizWidth": 8, "maxVizHeight": 300,
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                    "legend": {"calcs": [], "displayMode": "list", "placement": "bottom", "showLegend": False}},
        "fieldConfig": {"defaults": {"unit": unit, "color": {"mode": "thresholds"},
            "thresholds": {"mode": "percentage", "steps": [{"value": 0, "color": "green"}, {"value": 60, "color": "orange"}, {"value": 80, "color": "red"}]}},
            "overrides": []}}}

J = '{job="$job"}'
PANELS = [
 # (id, title, description, [queries], viz, x, y, w, h)
 (1, "Delivered rate",
  "Events per second the job is actually getting through, summed over all BD worker ranks, in kHz. Each worker counts every event psana hands it and divides by wall clock time, so delivery waits, analyzer time and time blocked sending to the h5 writers are all included. This is the real throughput of the job and the number to compare with the rate the data were recorded at, 71 kHz for MBES or 78 kHz for MRCO. If it is below that, the time breakdown panel shows which part is responsible. It counts events received by the workers, so on configs that veto shots the written rate is lower by the vetoed fraction.",
  [q(f"sum(tmo_bd_events_per_s{J}) / 1000", "delivered", "A")], stat("rotkhz"), 0, 0, 6, 8),
 (2, "Time breakdown per BD worker",
  "Where a BD worker's time goes, averaged over all worker ranks, in milliseconds per event. The three bands stack to the wall time one worker spends per event: 1000 divided by the total height is events per second per worker, and times the number of workers it is the delivered rate.\n\nbuild: waiting for psana to hand over the next event. Grows when the event builders or storage cannot keep up, for example a run on the cold storage tier.\n\nloop: time inside the analyzers. The real compute cost of the config and the only band code optimization changes.\n\nsend: time blocked sending to the h5 writer ranks. Writers accept data only between appends, so this band is writer backpressure. A healthy job shows a few hundredths of a millisecond. If it is comparable to or larger than loop, the job is writer bound and the fix is a larger PS_SRV_NODES in the config, not faster code.",
  [q(f"avg(tmo_bd_build_ms{J})", "build", "A"), q(f"avg(tmo_bd_loop_ms{J})", "loop", "B"), q(f"avg(tmo_bd_send_ms{J})", "send", "C")],
  timeseries("ms", stacked=True, fill=25, tooltip="multi"), 6, 0, 10, 16),
 (3, "Mean analyzer time per event",
  "Mean analyzer time per event, averaged over BD workers, one bar per analyzer in milliseconds. This is the cumulative mean since the start of the run, so it settles within the first minute and then changes slowly. The bars add up to the loop band in the time breakdown panel. The largest bar is where code optimization pays off. A bar much larger than on a comparable run usually means a config difference rather than a code one, for example an ATM x-ray marker that never fires and sends every shot down the background path.",
  [q(f'avg by (analyzer) (tmo_ana_ms{{job="$job", stage="analyze"}})', "{{analyzer}}", "A")], bargauge("ms"), 16, 0, 8, 8),
 (4, "Storage read speed",
  "How fast storage served reads of the index files (one line) and the bigdata files (one line per event builder), in MB/s on a log scale. These are burst rates during reads, not the job's data flow; gigabytes per second is normal for SSD or page cache and the lines should not be summed. A line that drops to tens of MB/s means that part of the run is on the cold storage tier and the job will stall on it. Both must be fast: the index files are tiny but the whole job waits for them. The fix is to restore the run to FFB, not to change the job.",
  [q(f"psana_smd0_read{J}", "index files (smd0)", "A"), q(f"psana_bd_read{J}", "bigdata, event builder {{rank}}", "B")],
  timeseries("MBs", log=True), 0, 8, 6, 8),
 (5, "Writer wait per BD worker",
  "Time each BD worker spent blocked inside the send to the h5 writers, in milliseconds per event, one line per worker rank. The send does not return until a writer accepts the batch, and writers accept only between appends, so this is the writer backpressure as each worker sees it. All lines together are the send band of the time breakdown; here you can see whether the wait is shared evenly or a few workers are starved.",
  [q(f"tmo_bd_send_ms{J}", "rank {{rank}}", "A")], timeseries("ms", show_legend=False), 16, 8, 8, 8),
 (6, "Who is waiting on whom",
  "Where the pipeline is queuing. Data flows from the index reader (smd0) to the event builders to the BD workers to the h5 writers. Each line is how long one stage waits on its neighbour, in milliseconds, one psana sample per request. The stage that is waiting has spare capacity; the stage it waits for is the bottleneck. Compare which lines are high, not their exact values.\n\nHealthy job: \"builder waits for BD workers\" and \"index reader waits for builders\" are high and the rest are low. The workers are the busiest stage, which is what you want.\n\n\"writers wait for BD workers\" at its floor of a few milliseconds while \"builder waits for BD workers\" is high: the writers are the limit and the workers are blocked sending to them. Raise PS_SRV_NODES in the config.\n\n\"BD workers wait for builder\" high: the builders cannot keep up. If \"builder waits for index reader\" is also high the index reader is the real limit, otherwise raise PS_EB_NODES.\n\n\"index reader waits for builders\" near zero with the delivered rate equal to the index rate: the index reader itself is the limit, usually because the index files are on the cold storage tier. Check the storage read speed panel. No config setting fixes it; the run has to be on fast storage.",
  [q(f"avg(psana_smd0_wait{J}) * 1000", "index reader waits for builders", "A"),
   q(f"avg(psana_eb_wait_smd0{J}) * 1000", "builder waits for index reader", "B"),
   q(f"avg(psana_eb_wait_bd{J}) * 1000", "builder waits for BD workers", "C"),
   q(f"avg(psana_bd_wait{J}) * 1000", "BD workers wait for builder", "D"),
   q(f"avg(psana_srv_wait{J}) * 1000", "writers wait for BD workers", "E")],
  timeseries("ms", log=True, legend="table", calcs=["lastNotNull"], tooltip="multi"), 0, 16, 16, 9),
 (7, "Event rate at each stage",
  "Event rate at each stage, in kHz: indexed by smd0, built by the event builders, delivered to the BD workers. In a steady job the three lines sit on top of each other. If they separate, the stage whose line drops first is the one hitting a limit, usually cold storage. The top two are clipped at 500 kHz because single cached chunks produce meaningless spikes.",
  [q(f"clamp_max(psana_smd0_rate{J}, 500)", "index reader", "A"),
   q(f"clamp_max(sum(psana_eb_rate{J}), 500)", "event builders", "B"),
   q(f"sum(psana_bd_ana_rate{J}) / 1000", "BD workers", "C")],
  timeseries("rotkhz", legend="table", calcs=["lastNotNull"], tooltip="multi"), 16, 16, 8, 9),
 (8, "Writer append speed, sampled",
  "How fast each h5 writer appends a batch to its file while it is appending, in thousands of events per second, one line per writer rank. psana sets this once per batch and the dashboard sees one sample every 5 seconds, so it is noisy, and it excludes the time spent receiving the batch. Read it as the writer's speed when busy, not as throughput, and do not sum it. A writer well below the others is a straggler the whole job waits for.",
  [q(f"psana_srv_rate{J}", "writer rank {{rank}}", "A")], timeseries("rotkhz", points=True), 0, 25, 8, 8),
 (9, "Writer wait for next batch, sampled",
  "How long each h5 writer sat waiting for the next batch of events to arrive, one line per writer rank, one sample per batch.\n\nLow, a few milliseconds: a batch was already waiting every time. The writers are the bottleneck and the BD workers are stuck sending to them. Raise PS_SRV_NODES in the config.\n\nHigh, tens of milliseconds or more: the writers keep running out of work. They are not the bottleneck.\n\nMirror of the writer wait per BD worker panel: when one goes up the other goes down. A few milliseconds is the floor because the transfer of a batch is counted here too.",
  [q(f"psana_srv_wait{J}", "writer rank {{rank}}", "A")], timeseries("s", points=True), 8, 25, 8, 8),
 (10, "Event builder rate by rank",
  "Events built per second by each event builder, in kHz, one psana sample per chunk. The lines should sit together; one builder well below the others is unbalanced and its workers are starved. Their sum is the event builders line on the rate at each stage panel.",
  [q(f"psana_eb_rate{J}", "event builder {{rank}}", "A")], timeseries("rotkhz", points=True), 16, 25, 8, 8),
 (11, "Delivered rate per BD worker",
  "Events per second each BD worker is getting through, as counted by psana every 1000 events, in Hz, one line per worker rank. Includes all waits, so it is per worker throughput, not compute. The sum over workers is the delivered rate. Use it to spot slow workers or an unbalanced node: in a healthy job the lines form a tight band.",
  [q(f"psana_bd_ana_rate{J}", "rank {{rank}}", "A")], timeseries("hertz", show_legend=False), 0, 33, 8, 8),
 (12, "Damage rate",
  "Events per second flagged as damaged by psana, per detector and damage type, in kHz, from psana's damage counter. A detector with a steady damage rate is missing data on those shots; configs with break_bool set drop such events before the analyzers run, so this also explains a gap between delivered and written rates.",
  [q(f'sum by (detname, damage) (rate(psana_damage_total{J}[1m])) / 1000', "{{detname}} {{damage}}", "A")], timeseries("rotkhz"), 8, 33, 16, 8),
]

elements, items = {}, []
for pid, title, desc, queries, viz, x, y, w, h in PANELS:
    name = f"panel-{pid}"
    elements[name] = {"kind": "Panel", "spec": {"id": pid, "title": title, "description": desc, "links": [],
        "data": {"kind": "QueryGroup", "spec": {"queries": queries, "transformations": [], "queryOptions": {}}}, "vizConfig": viz}}
    items.append({"kind": "GridLayoutItem", "spec": {"x": x, "y": y, "width": w, "height": h, "element": {"kind": "ElementReference", "name": name}}})

dash = {"apiVersion": "dashboard.grafana.app/v2", "kind": "Dashboard", "metadata": {"name": UID},
 "spec": {"title": TITLE, "editable": True, "liveNow": False, "preload": False, "tags": ["tmo", "psana"], "links": [], "cursorSync": "Crosshair",
  "annotations": [{"kind": "AnnotationQuery", "spec": {"query": {"kind": "DataQuery", "group": "grafana", "version": "v0", "datasource": {"name": "-- Grafana --"}, "spec": {}},
                   "enable": True, "hide": True, "iconColor": "rgba(0, 211, 255, 1)", "name": "Annotations & Alerts", "builtIn": True}}],
  "elements": elements, "layout": {"kind": "GridLayout", "spec": {"items": items}},
  "timeSettings": {"timezone": "browser", "from": "now-30m", "to": "now", "autoRefresh": "10s",
                   "autoRefreshIntervals": ["5s", "10s", "30s", "1m", "5m", "15m", "30m", "1h"], "hideTimepicker": False, "fiscalYearStartMonth": 0},
  "variables": [{"kind": "QueryVariable", "spec": {"name": "job", "label": "Slurm job", "current": {"text": "", "value": ""}, "hide": "dontHide",
      "refresh": "onDashboardLoad", "skipUrlSync": False,
      "query": {"kind": "DataQuery", "group": "prometheus", "version": "v0", "datasource": DS,
                "spec": {"qryType": 1, "query": "label_values(psana_bd_ana_rate, job)", "refId": "PrometheusVariableQueryEditor-VariableQuery"}},
      "regex": "", "regexApplyTo": "value", "sort": "numericalDesc", "definition": "label_values(psana_bd_ana_rate, job)",
      "options": [], "multi": False, "includeAll": False, "allowCustomValue": True}}],
  "preferences": {"layout": {"kind": "GridLayout", "spec": {"items": []}}}}}
out = sys.argv[1] if len(sys.argv) > 1 else "tmo_preproc_dashboard.json"
json.dump(dash, open(out, "w"), indent=2); print(f"wrote {out}: {len(PANELS)} panels")

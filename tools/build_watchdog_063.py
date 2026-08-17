from __future__ import annotations

import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

OLD = "0.6.2"
NEW = "0.6.3"
APP = "Warwick-Watchdog-Codex-App"
TEXT_EXTENSIONS = {
    ".py", ".ps1", ".psm1", ".cmd", ".bat", ".md", ".txt", ".json", ".xml",
    ".toml", ".ini", ".cfg", ".yaml", ".yml", ".html", ".htm", ".css", ".js", ".mjs",
}


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def replace_required(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"{label}: required source text was not found")
    return text.replace(old, new)


def patch_dashboard(path: Path) -> None:
    src = path.read_text(encoding="utf-8")

    src = replace_once(
        src,
        "expanded:null,chartPoints:[],tableZoom:",
        "expanded:null,chartPoints:[],chartSelection:null,tableZoom:",
        "chart selection state",
    )

    src = replace_once(
        src,
        "function openPanel(kind,index=0,embedded=false){kind=String(kind||'').toLowerCase();if(!panelModes[kind])return;if(!embedded&&!location.hash.startsWith('#panel/')){const route='/#panel/'+encodeURIComponent(kind)+'/'+(Number(index)||0);const child=window.open(route,'watchdog-panel-'+kind,'popup,width=1500,height=950,resizable=yes,scrollbars=yes');if(child)return}state.expanded={kind,index:Number(index)||0,mode:panelModes[kind][0]};renderExpandedPanel()}",
        "function openPanel(kind,index=0,embedded=false){kind=String(kind||'').toLowerCase();if(!panelModes[kind])return;const panelIndex=Number(index)||0;if(!embedded&&!location.hash.startsWith('#panel/')){const route='/#panel/'+encodeURIComponent(kind)+'/'+panelIndex,width=Math.min(1540,Math.max(1050,(screen.availWidth||1500)-36)),height=Math.min(1040,Math.max(760,(screen.availHeight||950)-48));const child=window.open(route,'watchdog-panel-'+kind+'-'+panelIndex,'popup,width='+width+',height='+height+',resizable=yes,scrollbars=yes');if(child)return}state.expanded={kind,index:panelIndex,mode:panelModes[kind][0]};state.chartSelection=null;renderExpandedPanel()}",
        "tight panel popup launcher",
    )

    src = replace_once(
        src,
        "function openPanelRoute(){const match=location.hash.match(/^#panel\\/([a-z-]+)(?:\\/(\\d+))?/);if(match)openPanel(match[1],Number(match[2]||0),true)}",
        "function openPanelRoute(){const match=location.hash.match(/^#panel\\/([a-z-]+)(?:\\/(\\d+))?/);if(match){document.body.classList.add('panel-popout');document.documentElement.classList.add('panel-popout-root');document.title=(panelTitles[match[1]]||'Watchdog Panel')+' · Warwick Watchdog';openPanel(match[1],Number(match[2]||0),true)}else{document.body.classList.remove('panel-popout');document.documentElement.classList.remove('panel-popout-root')}}",
        "panel-only route",
    )

    src = replace_once(
        src,
        "state.chartPoints.push({x:px,time:data.times[i],text:s.name+': '+formatChartValue(v,data.unit)})",
        "state.chartPoints.push({x:px,y:py,key:'series:'+si+':'+String(data.times[i]),time:data.times[i],text:s.name+': '+formatChartValue(v,data.unit),color:s.color})",
        "standard chart selectable points",
    )

    src = replace_once(
        src,
        "state.chartPoints.push({x:p.l+c*cw+cw/2,time:data.times[c],text:'Row '+(r+1)+': '+formatChartValue(v,data.unit)})",
        "state.chartPoints.push({x:p.l+c*cw+cw/2,y:p.t+r*rh+rh/2,key:'heat:'+r+':'+String(data.times[c]),time:data.times[c],text:'Row '+(r+1)+': '+formatChartValue(v,data.unit),color:'#63c9da'})",
        "heatmap selectable points",
    )

    src = replace_once(
        src,
        "state.chartPoints.push({x:p.l+(i+.5)*bw,time:'Distribution',text:`${Math.round(i*maxV/bins)}–${Math.round((i+1)*maxV/bins)}: ${v} samples`})",
        "state.chartPoints.push({x:p.l+(i+.5)*bw,y:p.t+p.ph-bh,key:'hist:'+i+':'+String(state.expanded?.kind||''),time:'Distribution',text:`${Math.round(i*maxV/bins)}–${Math.round((i+1)*maxV/bins)}: ${v} samples`,color:colors[0]})",
        "histogram selectable points",
    )

    src = replace_once(
        src,
        '<div class="chart-legend" id="expandedLegend"></div></div><aside class="expanded-side">',
        '<div class="chart-legend" id="expandedLegend"></div><div class="chart-click-hint"><span>Click a plotted sample to pin its exact timestamp and value.</span><strong id="chartSelectionReadout">No point pinned</strong></div></div><aside class="expanded-side">',
        "chart selection hint",
    )

    interactive_js = r'''
function chartNearestPoint(c,e){if(!state.chartPoints.length)return null;const rect=c.getBoundingClientRect(),mx=e.clientX-rect.left,my=e.clientY-rect.top;return state.chartPoints.reduce((best,p)=>{const dx=(Number(p.x)||0)-mx,dy=(Number.isFinite(Number(p.y))?Number(p.y):my)-my,d=dx*dx+dy*dy;return !best||d<best.d?{p,d}:best},null)?.p||null}
function chartTooltipText(p){return (p.time==='Distribution'?'Distribution':dt(p.time))+'\n'+p.text}
function positionChartTooltip(c,p){const tip=document.getElementById('chartTooltip');if(!tip||!p)return;const rect=c.getBoundingClientRect();tip.style.display='block';tip.style.left=Math.min(Math.max(8,rect.width-238),Math.max(8,(Number(p.x)||0)+12))+'px';tip.style.top=Math.max(8,(Number(p.y)||32)-34)+'px';tip.textContent=chartTooltipText(p)}
function drawChartSelection(x,w,h){const readout=document.getElementById('chartSelectionReadout');if(!state.chartSelection){if(readout)readout.textContent='No point pinned';return}const p=state.chartPoints.find(v=>v.key===state.chartSelection.key)||state.chartPoints.find(v=>v.time===state.chartSelection.time&&v.text===state.chartSelection.text);if(!p){state.chartSelection=null;if(readout)readout.textContent='No point pinned';return}state.chartSelection={key:p.key,time:p.time,text:p.text};const px=Number(p.x)||0,py=Number(p.y);if(Number.isFinite(py)){x.save();x.setLineDash([4,4]);x.lineWidth=1;x.strokeStyle='rgba(99,201,218,.48)';x.beginPath();x.moveTo(px,18);x.lineTo(px,h-43);x.moveTo(58,py);x.lineTo(w-18,py);x.stroke();x.setLineDash([]);x.fillStyle='#07100d';x.strokeStyle=p.color||'#63c9da';x.lineWidth=2.2;x.beginPath();x.arc(px,py,5,0,Math.PI*2);x.fill();x.stroke();x.strokeStyle='rgba(99,201,218,.52)';x.lineWidth=1;x.beginPath();x.arc(px,py,9,0,Math.PI*2);x.stroke();x.restore()}if(readout)readout.textContent=chartTooltipText(p).replace('\n',' · ');const c=document.getElementById('expandedChart');if(c)positionChartTooltip(c,p)}
function bindChartHover(c){c.onmousemove=e=>{if(state.chartSelection||!state.chartPoints.length)return;const near=chartNearestPoint(c,e);if(near)positionChartTooltip(c,near)};c.onmouseleave=()=>{if(state.chartSelection)return;const tip=document.getElementById('chartTooltip');if(tip)tip.style.display='none'};c.onclick=e=>{const near=chartNearestPoint(c,e);if(!near)return;state.chartSelection=state.chartSelection?.key===near.key?null:{key:near.key,time:near.time,text:near.text};drawExpandedChart();if(!state.chartSelection){const tip=document.getElementById('chartTooltip');if(tip)tip.style.display='none'}};c.style.cursor=state.chartPoints.length?'crosshair':'default'}
function drawExpandedChart(){if(!state.expanded)return;const c=document.getElementById('expandedChart'),p=prepExpanded(c);if(!p)return;const[x,w,h]=p,data=expandedSeries(),mode=state.expanded.mode;x.clearRect(0,0,w,h);if(mode==='heatmap')drawHeatMap(x,w,h,data);else if(mode==='histogram')drawHistogram(x,w,h,data);else if(mode==='radar')drawRadar(x,w,h,data);else if(mode==='donut')drawDonut(x,w,h);else drawStandardChart(x,w,h,data,mode==='timeline'?'line':mode);drawChartSelection(x,w,h);document.getElementById('expandedLegend').innerHTML=(data.series||[]).map(s=>`<span><b style="background:${s.color}"></b>${esc(s.name)}</span>`).join('');bindChartHover(c)}
'''.strip()
    src = replace_once(
        src,
        "function openModal(title,html){state.expanded=null;",
        interactive_js + "\nfunction openModal(title,html){state.expanded=null;state.chartSelection=null;",
        "interactive chart override",
    )

    src = replace_once(
        src,
        "function closeModal(){state.expanded=null;document.getElementById('modal').classList.remove('open');if(location.hash.startsWith('#panel/'))history.replaceState(null,'',location.pathname+location.search)}",
        "function closeModal(){state.expanded=null;state.chartSelection=null;if(location.hash.startsWith('#panel/')){if(window.opener&&!window.opener.closed){window.close();return}history.replaceState(null,'',location.pathname+location.search);document.body.classList.remove('panel-popout');document.documentElement.classList.remove('panel-popout-root')}document.getElementById('modal').classList.remove('open')}",
        "popout close behavior",
    )

    popout_css = r'''
/* v0.6.3 panel-only popouts, precise chart selection, and themed scrollbars */
html{scrollbar-width:thin;scrollbar-color:#3e624e #07100d}*{scrollbar-width:thin;scrollbar-color:#3e624e #07100d}
*::-webkit-scrollbar{width:11px;height:11px}*::-webkit-scrollbar-track{background:#07100d;border:1px solid #13251d}*::-webkit-scrollbar-thumb{background:linear-gradient(180deg,#456b55,#2d4b3b);border:2px solid #07100d;border-radius:999px;min-height:34px}*::-webkit-scrollbar-thumb:hover{background:linear-gradient(180deg,#5d856b,#3c614d)}*::-webkit-scrollbar-thumb:active{background:#6c9478}*::-webkit-scrollbar-corner{background:#07100d}*::-webkit-scrollbar-button{display:none;width:0;height:0}
.chart-click-hint{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 48px 0;padding-top:7px;border-top:1px solid rgba(54,83,68,.55);color:#6f877a;font-size:8px}.chart-click-hint strong{color:#9fcfbd;font:8px/1.4 "Cascadia Code",Consolas,monospace;text-align:right}.expanded-chart{touch-action:none}
html.panel-popout-root,html.panel-popout-root body{height:100%;min-height:0;overflow:hidden}body.panel-popout{height:100vh;min-height:0;background:var(--bg)}body.panel-popout .app{display:none!important}body.panel-popout .modal{display:grid!important;inset:0;padding:0;background:var(--bg);backdrop-filter:none}body.panel-popout .modal-card{width:100vw;height:100vh;max-height:none;border:0;border-radius:0;box-shadow:none;background:linear-gradient(150deg,#0d1d17,#06100c);display:flex;flex-direction:column}body.panel-popout .modal-head{flex:0 0 auto;min-height:48px;height:48px;padding:5px 12px;background:#0a1712;border-bottom:1px solid #2d493a}body.panel-popout .modal-body{flex:1 1 auto;min-height:0;max-height:none;padding:10px 12px 12px;overflow:auto}body.panel-popout .expanded-toolbar{margin-bottom:9px}body.panel-popout .expanded-chart{height:clamp(330px,50vh,590px)}body.panel-popout .history-preview{max-height:245px}body.panel-popout .chart-shell{padding:8px}body.panel-popout .chart-click-hint{margin-left:48px;margin-right:18px}
@media(max-width:850px){.chart-click-hint{margin-left:12px;margin-right:12px;align-items:flex-start;flex-direction:column}.chart-click-hint strong{text-align:left}body.panel-popout .modal-body{padding:8px}}
'''.strip()
    src = replace_once(src, "</style>", popout_css + "\n</style>", "v0.6.3 CSS")

    required = [
        "body.panel-popout .modal-card",
        "::-webkit-scrollbar-thumb",
        "chartSelection:null",
        "Click a plotted sample to pin its exact timestamp and value.",
        "function chartNearestPoint",
        "function drawChartSelection",
        "cursor=state.chartPoints.length?'crosshair':'default'",
    ]
    missing = [token for token in required if token not in src]
    if missing:
        raise RuntimeError(f"dashboard patch validation failed: {missing}")

    path.write_text(src, encoding="utf-8", newline="\n")


def replace_versions(root: Path) -> None:
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                raw = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                continue
        updated = raw.replace(OLD, NEW)
        if updated != raw:
            path.write_text(updated, encoding="utf-8", newline="\n")


def rename_versioned_paths(root: Path) -> Path:
    for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if OLD not in path.name:
            continue
        path.rename(path.with_name(path.name.replace(OLD, NEW)))
    if OLD in root.name:
        new_root = root.with_name(root.name.replace(OLD, NEW))
        root.rename(new_root)
        return new_root
    return root


def write_release_notes(release_dir: Path, zip_path: Path, sha256: str) -> None:
    readme = release_dir / "README.md"
    readme.write_text(
        f"""# {APP}-{NEW}\n\n"
        "UI-polish release based on the validated 0.6.2 package.\n\n"
        "## Included changes\n\n"
        "- Panel popouts now render as panel-only Watchdog surfaces that fill the popup viewport instead of sitting inside a loose full-dashboard backdrop.\n"
        "- All investigation popouts use the same compact panel-only treatment (CPU, RAM, GPU, combined GPU, storage, network, sources, incidents, and timeline).\n"
        "- Expanded charts now support click-to-pin selection. The clicked position snaps to the nearest real plotted sample, draws a precise crosshair/ring marker, and pins timestamp/value details until cleared.\n"
        "- Scrollbars are themed across the dashboard, popouts, modal bodies, history tables, source lists, incident lists, and raw evidence views to match the dark green Watchdog palette.\n"
        "- Popout sizing now adapts to the available display while staying resizable.\n\n"
        "## Package integrity\n\n"
        f"- SHA-256: `{sha256}`\n"
        f"- Package: `{zip_path.name}`\n"
        """,
        encoding="utf-8",
    )
    (release_dir / f"{APP}-{NEW}.sha256").write_text(f"{sha256}  {zip_path.name}\n", encoding="utf-8")


def main() -> int:
    repo = Path.cwd()
    source_zip = repo / "releases" / OLD / f"{APP}-{OLD}.zip"
    if not source_zip.exists():
        raise FileNotFoundError(source_zip)

    build = repo / ".build-watchdog-063"
    if build.exists():
        shutil.rmtree(build)
    extracted = build / "extracted"
    extracted.mkdir(parents=True)

    with zipfile.ZipFile(source_zip) as zf:
        zf.extractall(extracted)

    roots = [p for p in extracted.iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise RuntimeError(f"expected one package root, found {roots}")
    root = roots[0]

    replace_versions(root)
    root = rename_versioned_paths(root)

    working = root / f"{APP}-{NEW}-Working-App"
    dashboard = working / "watchdog" / "dashboard.py"
    if not dashboard.exists():
        raise FileNotFoundError(dashboard)
    patch_dashboard(dashboard)

    release_dir = repo / "releases" / NEW
    if release_dir.exists():
        shutil.rmtree(release_dir)
    release_dir.mkdir(parents=True)
    zip_path = release_dir / f"{APP}-{NEW}.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(root.parent))

    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad:
            raise RuntimeError(f"zip verification failed at {bad}")

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    write_release_notes(release_dir, zip_path, digest)

    print(f"working_app={working}")
    print(f"dashboard={dashboard}")
    print(f"zip={zip_path}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BUILD FAILED: {exc}", file=sys.stderr)
        raise

function dateTime(v){
  if(!v)return "—";
  const d=new Date(typeof v==="number"?v*1000:v);
  if(Number.isNaN(d.getTime()))return String(v);
  const datePart=d.toLocaleDateString(undefined,{day:"2-digit",month:"short",year:"numeric"});
  const timePart=d.toLocaleTimeString(undefined,{hour:"2-digit",minute:"2-digit",second:"2-digit"});
  return `${datePart} · ${timePart}`;
}
const state={scope:'world',maps:{},layers:{},aircraft:[],health:null};
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;fourths'[c]||c}));
const n=v=>v==null?'—':Number(v).toLocaleString();
const time=v=>v?new Date(v * (v < 1e12 ? 1000 : 1)).toLocaleTimeString():"-";
const age=v=>v?`${Math.max(0,Math.round(Date.now()/1000-Number(v)))} sec`:'—';
async function api(url,opts){const r=await fetch(url,opts);if(!r.ok){let m=`HTTP ${r.status}`;try{m=(await r.json()).error||m}catch{}throw Error(m)}return r.json()}
function page(name){$$('.page-view').forEach(x=>x.classList.toggle('active',x.id===`page-${name}`));$$('.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===name));const a=$(`.nav-item[data-page="${name}"]`);$('#pageTitle').textContent=a?a.textContent.trim():'Overview';$('#sidebar').classList.remove('open');setTimeout(()=>state.maps[name==='tracking'?'tracking':'overview']?.invalidateSize(),100);if(name==='flights')loadFlights();if(name==='airports')$('#airportSearch')?.focus();if(name==='analytics')loadAnalytics();if(name==='anomalies')loadAnomalies();if(name==='airport-intel')loadAirportIntel()}
$$('.nav-item').forEach(x=>x.addEventListener('click',()=>page(x.dataset.page)));$$('[data-goto]').forEach(x=>x.addEventListener('click',()=>page(x.dataset.goto)));$('#mobileMenu')?.addEventListener('click',()=>$('#sidebar').classList.toggle('open'));$('#refreshButton')?.addEventListener('click',refresh);

function setScope(s){
  state.scope=s;
  $$('.scope-btn').forEach(b=>b.classList.toggle('active',b.dataset.scope===s));
  $('#mapScopeLabel').textContent=s==='world'?'WORLDWIDE AIRSPACE':'INDIA AIRSPACE · APPROXIMATE BOUNDS';
  $('#trackingScopeText').textContent=`Scope: ${s==='world'?'Worldwide':'India (approximate bounds)'}`;
  Object.values(state.maps).forEach(m=>m.setView(s==='india'?[22.5,79]:[20,0],s==='india'?4:2));
  refresh();
}
$$('.scope-btn').forEach(b=>b.addEventListener('click',()=>setScope(b.dataset.scope)));

// ==========================================
// FEATURE 3: AIRSPACE FILTER LOGIC & HANDLERS
// ==========================================
window.activeAirspaceFilter = 'all';
window.flightHistoryTrails = {}; // Stores coordinate history for trajectory trails

function setAirspaceFilter(filterType) {
  window.activeAirspaceFilter = filterType;
  $$('.qf-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.filter === filterType);
  });
  // Re-render markers with the new filter applied
  markerUpdate('overview', state.aircraft);
  markerUpdate('tracking', state.aircraft);
}

function passesAirspaceFilter(flight) {
  const squawk = String(flight.squawk || '');
  const isEmergency = squawk === '7700' || flight.flagged === true;
  if (window.activeAirspaceFilter === 'emergency') return isEmergency;
  if (window.activeAirspaceFilter === 'commercial') return !isEmergency && (flight.baro_altitude_m || flight.altitude_ft || 0) > 0;
  return true;
}

// ==========================================
// FEATURE 2: ATC-GRADE POPUP & TRAIL GENERATOR
// ==========================================
function buildAtcPopupAndTrail(flight, map, polylinesLayer) {
  const hex = flight.icao24 || 'UNKNOWN';
  const callsign = (flight.callsign || hex).trim();
  const altMeters = flight.baro_altitude_m ?? (flight.altitude_ft ? flight.altitude_ft / 3.28084 : 0);
  const altFeet = Math.round(altMeters * 3.28084);
  const speedKnots = Math.round((flight.velocity_ms || (flight.ground_speed_kt ? flight.ground_speed_kt / 1.94384 : 0)) * 1.94384);
  const vertRate = Math.round((flight.vertical_rate || 0) * 196.85); // m/s to fpm
  const squawk = flight.squawk || 'N/A';
  const isEmergency = String(squawk) === '7700' || flight.flagged === true;

  // Record history trail coordinates (limit to last 10 points)
  if (flight.latitude != null && flight.longitude != null) {
    if (!window.flightHistoryTrails[hex]) window.flightHistoryTrails[hex] = [];
    const trail = window.flightHistoryTrails[hex];
    const last = trail[trail.length - 1];
    if (!last || last[0] !== flight.latitude || last[1] !== flight.longitude) {
      trail.push([flight.latitude, flight.longitude]);
      if (trail.length > 10) trail.shift();
    }

    // Draw trajectory trail line on map if layer provided
    if (trail.length > 1 && polylinesLayer) {
      const trailLine = L.polyline(trail, {
        color: isEmergency ? '#ef4444' : '#38bdf8',
        weight: 2,
        opacity: 0.65
      });
      polylinesLayer.addLayer(trailLine);
    }
  }

  // Terminal-Grade ATC HTML Layout Card
  return `
    <div style="font-family: 'Space Grotesk', monospace; min-width: 215px; color: #f8fafc;">
      <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid rgba(148,163,184,0.2); padding-bottom:6px; margin-bottom:8px;">
        <strong style="font-size:14px; color:${isEmergency ? '#f87171' : '#38bdf8'};">${esc(callsign)}</strong>
        <span style="font-size:10px; background:rgba(30,41,59,0.9); padding:2px 6px; border-radius:4px; color:#94a3b8;">ICAO: ${esc(hex)}</span>
      </div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; font-size:12px; margin-bottom:8px;">
        <div><span style="color:#64748b; font-size:10px; display:block;">ALTITUDE</span><strong>${n(altFeet)} ft</strong></div>
        <div><span style="color:#64748b; font-size:10px; display:block;">SPEED</span><strong>${n(speedKnots)} kts</strong></div>
        <div><span style="color:#64748b; font-size:10px; display:block;">VERT RATE</span><strong style="color:${vertRate >= 0 ? '#4ade80' : '#f87171'};">${vertRate >= 0 ? '+' : ''}${vertRate} fpm</strong></div>
        <div><span style="color:#64748b; font-size:10px; display:block;">SQUAWK</span><strong style="color:${isEmergency ? '#ef4444' : '#f8fafc'};">${esc(squawk)}</strong></div>
      </div>
      <div style="font-size:10px; color:#94a3b8; border-top:1px solid rgba(148,163,184,0.15); padding-top:4px; display:flex; justify-content:space-between;">
        <span>${esc(flight.origin_country || 'International')}</span>
        <span>HDG: ${n(flight.true_track || flight.heading)}°</span>
      </div>
    </div>
  `;
}

function makeMap(id,center,zoom,key){
  const el=document.getElementById(id);
  if(!el||!window.L){if(el)el.textContent='Map library unavailable. Check your internet connection.';return}
  const m=L.map(id,{preferCanvas:true}).setView(center,zoom);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{
    attribution:'© OpenStreetMap contributors',subdomains:'abc',maxZoom:19
  }).addTo(m);
  state.maps[key]=m;
  state.layers[key]=L.layerGroup().addTo(m);
  // Add dedicated polyline trail layer group above map
  state.layers[`${key}_trails`] = L.layerGroup().addTo(m);
}
function initMaps(){makeMap('flightMap',[20,0],2,'overview');makeMap('trackingMap',[20,0],2,'tracking')}

function markerUpdate(key,rows){
  const layer=state.layers[key];
  const trailLayer=state.layers[`${key}_trails`];
  if(!layer)return;
  layer.clearLayers();
  if(trailLayer) trailLayer.clearLayers();

  const icon=L.divIcon({className:'',html:'<div class="live-aircraft-marker">✈</div>',iconSize:[23,23],iconAnchor:[11,11]});
  
  rows.forEach(a=>{
    if(a.latitude==null||a.longitude==null)return;
    // Apply quick filter check
    if(!passesAirspaceFilter(a))return;

    const popupHtml=buildAtcPopupAndTrail(a, state.maps[key], trailLayer);
    L.marker([a.latitude,a.longitude],{icon}).bindPopup(popupHtml).addTo(layer);
  });
}

function tableRows(rows){
  const filteredRows = rows.filter(passesAirspaceFilter);
  const body=$('.table-panel tbody');
  if(body)body.innerHTML=filteredRows.slice(0,12).map(a=>`<tr><td><strong>${esc(a.callsign||'—')}</strong><br><small>${esc(a.icao24)}</small></td><td>${n(a.altitude_ft)} ft</td><td>${n(a.ground_speed_kt)} kt</td><td>${n(a.heading)}°</td><td>${esc(age(a.last_contact))}</td><td><span class="table-status">${a.squawk==='7700'?'REVIEW':'OBSERVED'}</span></td></tr>`).join('')||'<tr><td colspan="6" class="table-empty">No aircraft matching current filter in this snapshot.</td></tr>';
}

function connection(health){
  state.health=health;
  const fresh=Boolean(health.feed_fresh || health.last_success_at);
  const label=$('.system-status span:last-child');
  if(label)label.textContent=fresh?'Live feed connected':health.last_error?'Feed delayed · see status':'Backend connected · awaiting first fetch';
  const dot=$('.system-status .pulse-dot');dot?.classList.toggle('muted',!fresh);
  const title=$('.connection-top strong'),p=$('.connection-card p'),tag=$('.connection-tag');
  if(title)title.textContent=fresh?'Live collector connected':'Collector connected';
  if(p)p.textContent=`Source: ${health.source}. Last successful fetch: ${time(health.last_success_at)}. ${health.last_error?`Latest error: ${health.last_error}`:''}`;
  if(tag)tag.textContent=fresh?'DATA FEED ACTIVE':health.last_error?'FEED DELAYED':'WAITING FOR FEED';
  const banner=$('.preview-banner');
  if(banner){
    banner.querySelector('strong').textContent=fresh?'Backend connected · live aircraft data received':'Backend connected · waiting for source data';
    banner.querySelector(':scope > div span').textContent=health.last_error?`Source error: ${health.last_error}`:`Collector polls every ${Math.round(health.poll_interval_seconds/60)} minutes; dashboard refreshes every ${health.display_refresh_seconds} seconds.`;
    banner.querySelector('.preview-pill').textContent=fresh?'CONNECTED':'WAITING';
  }
}

async function refresh(){
  try{
    const [h,s,a,an,e]=await Promise.all([
      api('/api/health'),
      api(`/api/analytics/summary?scope=${state.scope}`),
      api(`/api/aircraft?scope=${state.scope}&limit=2500&airborne_only=false`),
      api(`/api/anomalies?scope=${state.scope}&status=open&limit=8`),
      api('/api/events?limit=8')
    ]);
    connection(h);
    state.aircraft=a.aircraft||[];
    $('#aircraftMetric').textContent=n(s.airborne);
    $('#anomalyMetric').textContent=n(s.active_anomalies);
    $('.metric-card:nth-child(3) .metric-value').textContent=h.feed_fresh?'Fresh':h.last_error?'Delayed':'Waiting';
    $('.metric-card:nth-child(3) .metric-foot').textContent=`Last source fetch · ${dateTime(h.last_success_at)}`;
    $('.metric-card:nth-child(4) .metric-value').textContent=n(s.airports_indexed);
    $('.metric-card:nth-child(4) .metric-foot').textContent=`${n(s.runways_indexed)} runway records indexed`;
    markerUpdate('overview',state.aircraft);
    markerUpdate('tracking',state.aircraft);
    tableRows(state.aircraft);
    renderAnomalies(an.events||[]);
    renderEvents(e.events||[]);
    if($('#analyticsAircraft'))loadAnalytics();
  }catch(err){
    const label=$('.system-status span:last-child');
    if(label)label.textContent=`Backend unavailable: ${err.message}`;
    $('.connection-top strong').textContent='Backend not connected';
    $('.connection-card p').textContent='Start backend/start_windows.bat and refresh this page.';
  }
}

function renderAnomalies(events){const panel=$('.alert-panel');if(!panel)return;let node=$('.anomaly-list',panel);if(!node){node=document.createElement('div');node.className='anomaly-list';panel.appendChild(node)}node.innerHTML=events.length?events.map(e=>`<div class="anomaly-row"><span class="anomaly-indicator ${esc(e.severity)}"></span><div><strong>${esc(e.title)}</strong><p>${esc(e.callsign||e.icao24)} · ${esc(e.explanation)}</p><small>${esc(e.created_at)}</small></div></div>`).join(''):'<div class="empty-state"><strong>No open anomaly candidates</strong><p>This is not a fault. Detection events appear only when configured rules identify a candidate.</p></div>';$('.nav-count').textContent=events.length}
function renderEvents(events){const c=$('.feed-panel');if(!c)return;let node=$('.event-list',c);if(!node){node=document.createElement('div');node.className='event-list';c.appendChild(node)}node.innerHTML=events.length?events.map(e=>`<div class="event-row"><span class="event-pin"></span><div><strong>${esc(e.callsign||e.icao24)}</strong><p>${esc(e.origin_country||'Aircraft')} · observed ${time(Number(e.observed_at)*1000)}</p></div></div>`).join(''):'<div class="event-empty"><div><strong>No observations stored yet</strong><p>New events appear after the first successful collector run.</p></div></div>'}
async function loadFlights(q=''){try{const d=await api(`/api/flights/search?scope=${state.scope}&q=${encodeURIComponent(q)}`);$('#flightResultCount').textContent=`${n(d.count)} aircraft in current snapshot`;$('#explorerStatus').textContent=state.health?.feed_fresh?'LIVE SNAPSHOT':'LATEST SNAPSHOT';$('#explorerRows').innerHTML=d.aircraft.map(a=>`<tr class="flight-select" data-icao="${esc(a.icao24)}"><td><strong>${esc(a.callsign||'—')}</strong><br><small>${esc(a.icao24)}</small></td><td>${esc(a.origin_country||'—')}</td><td>${n(a.baro_altitude_m==null?null:a.baro_altitude_m*3.28084)} ft</td><td>${n(a.velocity_ms==null?null:(a.velocity_ms*1.94384).toFixed(1))} kt</td><td>${n(a.true_track)}°</td><td>${age(a.last_contact)}</td></tr>`).join('')||'<tr><td colspan="6" class="table-empty">No matching aircraft in the latest stored snapshot.</td></tr>';$$('.flight-select').forEach(tr=>tr.addEventListener('click',()=>showFlight(tr.dataset.icao)))}catch(e){$('#explorerRows').innerHTML=`<tr><td colspan="6">${esc(e.message)}</td></tr>`}}
$('#explorerSearchBtn')?.addEventListener('click',()=>loadFlights($('#explorerSearch').value));$('#explorerSearch')?.addEventListener('keydown',e=>{if(e.key==='Enter')loadFlights(e.target.value)});$('#explorerClearBtn')?.addEventListener('click',()=>{$('#explorerSearch').value='';loadFlights()});
async function showFlight(id){try{const [d,h]=await Promise.all([api(`/api/flights/search?scope=world&q=${encodeURIComponent(id)}`),api(`/api/flights/${encodeURIComponent(id)}/history`)]);const a=d.aircraft[0];if(!a)return;$('#flightDetail').innerHTML=`<div class="panel-heading"><div><div class="panel-kicker">AIRCRAFT DETAIL</div><h3>${esc(a.callsign||a.icao24)}</h3></div><span class="preview-pill">${esc(a.origin_country||'Unknown country')}</span></div><div class="detail-grid"><div><b>ICAO24</b><span>${esc(a.icao24)}</span></div><div><b>Altitude</b><span>${n(a.baro_altitude_m==null?null:a.baro_altitude_m*3.28084)} ft</span></div><div><b>Ground speed</b><span>${n(a.velocity_ms==null?null:(a.velocity_ms*1.94384).toFixed(1))} kt</span></div><div><b>Heading</b><span>${n(a.true_track)}°</span></div><div><b>Squawk</b><span>${esc(a.squawk||'—')}</span></div><div><b>Last contact</b><span>${time(a.last_contact*1000)}</span></div></div><p class="subheading">Stored history points: ${n(h.observations.length)}. History accumulates only while SkyWatch is running and collecting observations.</p>`}catch(e){$('#flightDetail').textContent=e.message}}
async function searchAirports(q){try{const d=await api(`/api/airports/search?q=${encodeURIComponent(q)}`);$('#airportResultCount').textContent=`${d.airports.length} matching airports`;$('#airportRows').innerHTML=d.airports.map(a=>`<button class="airport-result" data-airport="${a.id}"><strong>${esc(a.name)}</strong><span>${esc(a.municipality||'')} · ${esc(a.iso_country||'')} · ${esc(a.iata_code||a.icao_code||a.ident||'')}</span></button>`).join('')||'<div class="empty-large"><strong>No matching airport</strong><p>Try a different airport name or code.</p></div>';$$('[data-airport]').forEach(b=>b.addEventListener('click',()=>showAirport(b.dataset.airport)))}catch(e){$('#airportRows').textContent=`Airport search failed: ${e.message}`}}
$('#airportSearchBtn')?.addEventListener('click',()=>searchAirports($('#airportSearch').value));$('#airportSearch')?.addEventListener('keydown',e=>{if(e.key==='Enter')searchAirports(e.target.value)});
async function showAirport(id){try{const a=(await api(`/api/airports/${id}`)).airport;if(!a)return;const r=await api(`/api/airports/${id}/runways`);$('#airportDetail').innerHTML=`<h3>${esc(a.name)}</h3><div class="detail-grid"><div><b>Location</b><span>${esc(a.municipality||'—')}, ${esc(a.iso_country||'')}</span></div><div><b>Codes</b><span>${esc(a.iata_code||'—')} / ${esc(a.icao_code||a.ident||'—')}</span></div><div><b>Elevation</b><span>${n(a.elevation_ft)} ft</span></div><div><b>Coordinates</b><span>${n(a.latitude)}, ${n(a.longitude)}</span></div></div><h4>Runways (${r.runways.length})</h4><div class="table-wrap"><table><thead><tr><th>DESIGNATION</th><th>LENGTH</th><th>WIDTH</th><th>SURFACE</th><th>STATUS</th></tr></thead><tbody>${r.runways.map(w=>`<tr><td>${esc(w.le_ident||'—')} / ${esc(w.he_ident||'—')}</td><td>${n(w.length_ft)} ft</td><td>${n(w.width_ft)} ft</td><td>${esc(w.surface||'—')}</td><td>${w.closed?'Closed':'Listed'}</td></tr>`).join('')||'<tr><td colspan="5">No runway records available.</td></tr>'}</tbody></table></div>`}catch(e){$('#airportDetail').textContent=e.message}}
async function loadAnalytics(){try{const [s,c]=await Promise.all([api(`/api/analytics/summary?scope=${state.scope}`),api(`/api/analytics/countries?scope=${state.scope}`)]);[['analyticsAircraft',s.aircraft_in_view],['analyticsObservations',s.observations_stored],['analyticsAirports',s.airports_indexed],['analyticsRunways',s.runways_indexed]].forEach(([id,v])=>{if($('#'+id))$('#'+id).textContent=n(v)});$('#countryStats').innerHTML=c.countries.map(x=>`<div class="stat-row"><strong>${esc(x.country)}</strong><span>${n(x.aircraft)} aircraft</span><i style="width:${Math.max(2,Math.round(x.aircraft/(c.countries[0]?.aircraft||1)*100))}%"></i></div>`).join('')||'No country-level aircraft observations yet.'}catch(e){$('#countryStats').textContent=e.message}}
async function loadAnomalies(){try{const d=await api(`/api/anomalies?scope=${state.scope}&status=all&limit=100`);const p=$('#page-anomalies .panel');if(p){let old=$('.anomaly-list',p);if(!old){old=document.createElement('div');old.className='anomaly-list';p.appendChild(old)}old.innerHTML=d.events.map(e=>`<div class="anomaly-row"><div><strong>${esc(e.title)}</strong><p>${esc(e.explanation)}</p><small>${esc(e.status)} · ${esc(e.created_at)}</small></div><select data-status-id="${e.id}"><option ${e.status==='open'?'selected':''}>open</option><option ${e.status==='reviewed'?'selected':''}>reviewed</option><option ${e.status==='resolved'?'selected':''}>resolved</option></select></div>`).join('')||'<p class="subheading">No anomaly records are stored. The system does not invent detections.</p>';$$('[data-status-id]').forEach(x=>x.addEventListener('change',async()=>{await api(`/api/anomalies/${x.dataset.statusId}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:x.value})})}))}}catch(e){console.warn(e)}}
async function loadAirportIntel(){try{const [s,h]=await Promise.all([api(`/api/analytics/summary?scope=${state.scope}`),api('/api/health')]);$('#intelAirportCount').textContent=n(s.airports_indexed);$('#intelRunwayCount').textContent=n(s.runways_indexed);$('#intelAircraftCount').textContent=n(s.airports_indexed);$('#intelFreshness').textContent=h.feed_fresh?'Fresh':h.last_error?'Delayed':'Waiting'}catch(e){$('#nearestResults').textContent=e.message}}
$('#nearestBtn')?.addEventListener('click',async()=>{const lat=$('#nearLat').value,lon=$('#nearLon').value;if(!lat||!lon){$('#nearestResults').textContent='Enter both coordinates.';return}try{const d=await api(`/api/airports/nearest?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}&limit=10`);$('#nearestResults').innerHTML=d.airports.map(a=>`<div class="airport-result"><strong>${esc(a.name)}</strong><span>${esc(a.municipality||'')} · ${esc(a.iso_country||'')} · ${n(a.distance_km)} km away · ${esc(a.iata_code||a.icao_code||a.ident||'')}</span></div>`).join('')||'No nearby airports found in the reference database.'}catch(e){$('#nearestResults').textContent=e.message}});
$('#downloadReport')?.addEventListener('click',()=>{const scope=$('#reportScope').value,kind=$('#reportKind').value;const a=document.createElement('a');a.href=`/api/reports/export?scope=${scope}&kind=${kind}`;a.download=`skywatch_${scope}_${kind}.csv`;document.body.appendChild(a);a.click();a.remove();$('#reportMessage').textContent='CSV export requested. If there are no stored records, the report will explain that.'});
function clock(){const d=new Date();$('#clock').textContent=d.toLocaleTimeString();$('#dateLine').textContent=d.toLocaleDateString(undefined,{weekday:'long',day:'numeric',month:'short',year:'numeric'})}initMaps();clock();setInterval(clock,1000);refresh();setInterval(refresh,20000);
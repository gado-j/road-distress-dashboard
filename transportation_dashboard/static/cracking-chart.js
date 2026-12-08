'use strict';
// Categories come from saved model class metadata or saved review labels.
// A generic Crack label stays generic; no TxDOT subtype is inferred.
const crackColors = ['#008d94','#8bb395','#edae3b','#5279aa','#9270b5','#ba7951'];
const chartEscape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const isCrackLabel = label => /crack/i.test(String(label || ''));

function chartLabels(asset, source) {
 if (source === 'demo') return asset.legacy_demo ? [asset.legacy_demo.predicted_hazard_type].filter(Boolean) : null;
 if (source === 'expert') return asset.expert_annotated ? [asset.expert_hazard_type].filter(Boolean) : null;
 if (asset.analysis_status !== 'completed') return null;
 const result = asset.model_result;
 if (result) return (result.classes || []).filter(item => item.label !== 'Background').map(item => item.label);
 return asset.predicted_hazard_type && asset.predicted_hazard_type !== 'No distress predicted' ? [asset.predicted_hazard_type] : [];
}

function crackingSummary(records, source) {
 const labelsByImage = records.map(asset => chartLabels(asset, source));
 const available = new Set();
 // New runs carry every checkpoint class, including classes with zero detections.
 if (source === 'model') for (const asset of records) {
  if (asset.analysis_status !== 'completed') continue;
  for (const label of asset.model_result?.class_names || []) if (isCrackLabel(label)) available.add(label);
 }
 for (const labels of labelsByImage) for (const label of labels || []) if (isCrackLabel(label)) available.add(label);
 const categories = [...available].sort((a,b) => a.localeCompare(b, undefined, {sensitivity:'base'}));
 const counts = categories.map(() => 0);
 let unassessed = 0, other = 0, matchedImages = 0;
 for (const labels of labelsByImage) {
  if (labels === null) { unassessed++; continue; }
  const cracks = new Set(labels.filter(isCrackLabel));
  if (cracks.size) matchedImages++;
  cracks.forEach(label => counts[categories.indexOf(label)]++);
  if (labels.some(label => !isCrackLabel(label))) other++;
 }
 return {categories, counts, unassessed, other, matchedImages, total:counts.reduce((a,b)=>a+b,0)};
}

function renderCrackingChart(records) {
 const mode=document.querySelector('#crackMode').value;
 const select=document.querySelector('#crackPeriod');
 const previous=select.value;
 const periods=groupUploadPeriods([],mode).reverse();
 select.replaceChildren(...periods.map(p=>new Option(p.label,String(p.key))));
 if(periods.some(p=>String(p.key)===previous))select.value=previous;
 const key=Number(select.value);
 const perYear=mode==='year'?1:mode==='quarter'?4:12;
 const selected=records.filter(a=>{const d=uploadCalendarDate(a.upload_date);return d && d.year*perYear+Math.floor((d.month-1)/(12/perYear))===key;});
 const source=document.querySelector('#crackSource').value;
 const summary=crackingSummary(selected,source);
 const {categories,counts,total}=summary;
 let offset=0;
 const arcs=counts.map((count,index)=>{
  const length=total?count/total*100:0;
  const color=crackColors[index%crackColors.length];
  const arc=length?`<circle class="donut-segment" cx="120" cy="120" r="88" pathLength="100" fill="none" stroke="${color}" stroke-width="36" stroke-dasharray="${length} ${100-length}" stroke-dashoffset="${-offset}" transform="rotate(-90 120 120)"><title>${chartEscape(categories[index])}: ${count} (${length.toFixed(1)}%)</title></circle>`:'';
  offset+=length;return arc;
 }).join('');
 document.querySelector('#crackDonut').innerHTML=`<svg viewBox="0 0 240 240" role="img" aria-labelledby="crackSvgTitle crackSvgDescription"><title id="crackSvgTitle">Cracking distribution</title><desc id="crackSvgDescription">${categories.map((label,i)=>`${chartEscape(label)}: ${counts[i]}`).join('; ')}. ${total?'Percentages are shares of crack labels.':'No crack labels available.'}</desc><circle cx="120" cy="120" r="88" fill="none" stroke="#edf1f2" stroke-width="36"/>${arcs}<text class="donut-total" x="120" y="119" text-anchor="middle">${total}</text><text class="donut-caption" x="120" y="140" text-anchor="middle">Crack labels</text></svg>`;
 document.querySelector('#crackLegend').innerHTML=categories.map((label,i)=>`<li><span class="legend-dot" style="background:${crackColors[i%crackColors.length]}"></span><div><strong>${chartEscape(label)}</strong><span>${counts[i]} · ${total?(counts[i]/total*100).toFixed(1):'0'}%</span></div></li>`).join('');
 document.querySelector('#crackEmpty').hidden=total>0;
 document.querySelector('#crackEmpty').textContent=source==='demo'?'No demo cracking labels in this period.':source==='expert'?'No saved expert crack labels in this period.':'No saved model crack predictions in this period. Unsaved previews are not counted.';
 document.querySelector('#crackSourceNote').textContent=source==='demo'?'Historical demo labels · not model predictions':source==='expert'?'Saved expert assessments':'Saved model predictions';
 document.querySelector('#crackCounts').textContent=`${summary.matchedImages} images with crack labels · ${summary.unassessed} without a ${source==='demo'?'demo label':source==='expert'?'review':'saved analysis'} · ${summary.other} with other distress`;
 document.querySelector('#crackMappingNote').textContent='Labels are shown as saved by the selected source. Generic Crack does not identify a TxDOT crack subtype. Each label is counted once per image.';
}

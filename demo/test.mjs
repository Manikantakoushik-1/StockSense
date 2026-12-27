import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {total,periodTotals,skuTotals,plan} from './core.js';
const d=JSON.parse(readFileSync(new URL('./snapshot.json',import.meta.url)));
test('snapshot and distinct order reconciliation',()=>{
 assert.equal(d.currency,'INR');assert.equal(d.lines,16730);assert.equal(d.dates.length,180);assert.equal(d.products.length,12);assert.equal(periodTotals(d,180)[3],8702);
 for(let i=0;i<180;i++) for(let k=0;k<3;k++) assert.equal(d.products.reduce((a,p)=>a+p.daily[i][k],0),d.daily[i][k]);
});
test('period and product totals reconcile',()=>{for(const days of [30,60,90,180]){const result=skuTotals(d,days);assert.equal(result.reduce((n,p)=>n+p.revenue,0),periodTotals(d,days)[0]);assert.ok(result.every((p,i)=>i===0||p.revenue<=result[i-1].revenue))}});
test('all original model forecasts have chronological holdouts, finite metrics and nonnegative future points',()=>{
 for(const p of d.products){const f=p.forecast;assert.equal(f.model_name,'RandomForestRegressor');assert.equal(f.future.length,30);assert.ok(f.holdout.length>=6);assert.equal(f.holdout.length,f.evaluation.testing_observations);assert.ok(f.future.every(r=>r.date>f.coverage.last_sale_date&&Number.isFinite(r.predicted_demand)&&r.predicted_demand>=0));assert.ok(f.holdout.every(r=>r.date<=f.coverage.last_sale_date&&r.date>=f.evaluation.split_date));assert.ok(Number.isFinite(f.evaluation.model_mae));assert.ok(Number.isFinite(f.evaluation.baseline_mae));assert.equal(f.evaluation.model_beats_baseline,f.evaluation.model_mae<f.evaluation.baseline_mae)}
});
test('inventory policy matches normal-demand formula and handles reserved/on-order stock',()=>{const x=plan({mean:10,std:2,stock:20,lead:7,review:7,service:95,reserved:5,onOrder:10});assert.equal(x.position,25);assert.equal(x.quantity,Math.ceil(140+x.safety-25));assert.equal(x.status,'Reorder now');assert.ok(Math.abs(x.safety-1.644853626951*2*Math.sqrt(7))<1e-8)});
test('invalid inventory values are rejected',()=>{assert.throws(()=>plan({mean:5,std:2,stock:0,lead:7,review:7,service:95,reserved:1}));assert.throws(()=>plan({mean:5,std:2,stock:5,lead:0,review:7,service:95}))});

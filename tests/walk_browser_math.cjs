'use strict';
const fs = require('node:fs');
const {run, randomFaults} = require('./walk_pauli_reference.cjs');

// Reproducible draws in the JS circuit, replayed in Stim by the Python test.
let seed = 1234;
function next() {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 2**32;
}
const {model, cases} = JSON.parse(fs.readFileSync(0, 'utf8'));
for (let i = 0; i < 10; ++i) cases.push(randomFaults(model, model.p, next));
const shots = cases.map(faults => {
  const {raw, changes, events, actual, matching, predicted, failed} = run(model, faults);
  return {faults, raw, changes, events, actual, matching, predicted, failed};
});
process.stdout.write(JSON.stringify(shots));

// Cross-check the backwards detecting regions against independently replayed
// single faults. A flip occurs exactly where a Pauli anticommutes with a mark.
const {support}=require('./walk_pauli_reference.cjs');
const assert=require('node:assert/strict');
const flows=[...model.checks,...model.observables].map(ids=>support(model,ids));
for(const faults of cases.filter(row=>row.length===1)){
  const [[t,q,p]]=faults;
  const shot=run(model,faults);
  flows.forEach(({times},i)=>{
    const row=times.get(t),a=row?.[q] || 0,b={X:1,Z:2,Y:3}[p];
    const outcome=i<model.checks.length?shot.events.includes(i):Boolean(shot.actual & (1<<(i-model.checks.length)));
    assert.equal(Boolean(a && a!==b),outcome);
  });
}

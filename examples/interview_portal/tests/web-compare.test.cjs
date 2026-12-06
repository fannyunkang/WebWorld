const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const base = path.join(__dirname, '..');
const context = vm.createContext({URL});
vm.runInContext(readFileSync(path.join(base,'live','web-compare.js'),'utf8'),context);

function trajectory(task, strategy) {
  return JSON.parse(readFileSync(path.join(base,'web-demo','benchmarks','workbench-check',
    'bookstore',strategy,String(task),'trajectory.json'),'utf8'));
}

test('early termination leaves an empty action slot and aligns the two grades', () => {
  const rows = context.alignTrajectory(trajectory(9005,'direct'), trajectory(9005,'retrieval'));
  assert.equal(rows.findIndex(r=>context.difference(r)),1);
  assert.equal(rows[2].direct,undefined);
  assert.equal(rows[2].retrieval.task_state.phase,'action');
  assert.equal(rows[3].direct.execution_feedback.result.score,0);
  assert.equal(rows[3].retrieval.execution_feedback.result.score,1);
});

test('same price and actions agree despite timing differences, a changed locator does not', () => {
  const rows = context.alignTrajectory(trajectory(9002,'direct'), trajectory(9002,'retrieval'));
  assert.equal(rows.findIndex(r=>context.difference(r)),-1);
  rows[1].retrieval.action.parameters.selector='a.different-target';
  assert.equal(context.difference(rows[1]),'动作参数不同');
});

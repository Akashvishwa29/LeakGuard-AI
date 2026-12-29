import { readFileSync, writeFileSync, renameSync, existsSync } from 'node:fs'
import { createInterface } from 'node:readline'
import { AgentWorkflowRunner, createOmega, defineWorkflow, tool, toolStep,
         inputStep, outputStep } from '@future-agi/omega-core'

const replies = createInterface({input:process.stdin})[Symbol.asyncIterator]()
const steps = ['ingest','investigate','report']
const tools = steps.map(name => tool({
  name, annotations:{idempotent:true}, description: 'LeakGuard local ' + name, inputSchema:{job:'string'},
  async execute({job}) {
    process.stdout.write('LG:' + JSON.stringify({name,job}) + '\n')
    const {value,done} = await replies.next()
    if (done) throw Error('Supervisor disconnected')
    return JSON.parse(value)
  }
}))
const {workflow} = defineWorkflow({
  name:'LeakGuard reconciliation',
  steps:[inputStep(), ...tools.map((t,i) => toolStep(steps[i],t,{
    arguments:{job:'{{input.job}}'}
  })), outputStep('final',{inputFrom:'nodes.report.content'})]
})
const app = createOmega({tools,providers:[]})
const file = 'checkpoint.json'
const runner = new AgentWorkflowRunner({
  runtime:app.runtime, agents:[],
  async onEvent(e) {
    if(e.kind !== 'workflow.checkpointed') return
    writeFileSync(file+'.tmp',JSON.stringify(e.checkpoint),{flush:true})
    renameSync(file+'.tmp',file)
  }
})
const input = {job:process.argv[2]}
const checkpoint = existsSync(file) && JSON.parse(readFileSync(file,'utf8'))
if(checkpoint && checkpoint.state.input.job !== input.job) throw Error('Checkpoint mismatch')
console.error(checkpoint ? 'Omega resuming' : 'Omega starting', process.pid)
const run = checkpoint
  ? await runner.resume(workflow,{input},{checkpoint})
  : await runner.run(workflow,{input})
if(run.status !== 'succeeded') throw Error('Workflow failed: '+JSON.stringify(run.error))
process.exit(0)

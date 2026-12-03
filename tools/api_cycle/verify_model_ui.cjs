const fs=require('fs'),vm=require('vm'),assert=require('assert'),crypto=require('crypto');
const source=fs.readFileSync(require('path').resolve(__dirname,'../../ab_branch_gateway/static/src/central_master.js'),'utf8').replace(/^import .*;\n/gm,'');
let dialogs=[],notifications=[];
const dialog={add:(component,props)=>{dialogs.push({component,props});}};
class Customer { _branchId(){return 3;} async create(){this.legacy=true;} }
class Submit { setup(){this.dialog=dialog;} openCustomerLookup(){this.dialog.add(Customer,{});} }
class POS {static components={AbSalesPosCustomerLookupDialog:Customer,AbSalesPosSubmitDialog:Submit};setup(){this.dialog=dialog;} }
class Form {setup(){} async save(){this.legacy=true;return true;} }
class Component {constructor(props){this.props=props;}}
const maps={actions:new Map([['ab_sales.pos',POS]]),views:new Map()};
const registry={category:(name)=>({get:key=>maps[name].get(key),add:(key,value)=>maps[name].set(key,value)})};
vm.runInNewContext(source,{uuid:()=>crypto.randomBytes(8).toString('hex'),registry,formView:{},FormController:Form,Component,useState:x=>x,Dialog:class{},useService:()=>({add:(s)=>notifications.push(s)}),_t:s=>s,xml:(a)=>a.join(''),crypto:crypto.webcrypto});
(async()=>{
 const Controller=maps.views.get('ab_central_master_form').Controller;
 for(const status of [{state:'queued',replicated:false},{state:'completed',replicated:false},{state:'completed',replicated:true,local_id:17},{state:'rejected',replicated:false}]){
  let discarded=0,loaded=[],actions=[],ids=[];
  const controller=new Controller();controller.setup();controller.props={resModel:'ab_doctor'};
  controller.model={root:{resId:false,checkValidity:async()=>true,getChanges:async()=>({name:'Doctor'}),isDirty:async()=>true,discard:async()=>discarded++},load:async(x)=>loaded.push(x)};
  controller.actionService={doAction:async(x)=>actions.push(x)};
  controller.orm={call:async(_m,method,args,kwargs)=>{if(method==='master_options')return{enabled:true,writable_fields:['name']};if(method==='submit_master'){ids.push(kwargs.request_id);return{request_id:kwargs.request_id};}return status;}};
  const ok=await controller.save();assert.equal(ok,status.state!=='rejected');
  assert.equal(discarded,status.state==='rejected'?0:1);
  assert.equal(loaded.length,status.replicated?1:0);if(status.replicated)assert.equal(loaded[0].resId,17);
  if(status.state==='queued'){await controller.save();assert.equal(ids[0],ids[1]);}
 }
 console.log('PASS UI form controller: queued, Central-only, replicated, rejected, stable retry identity');
 const NewPOS=maps.actions.get('ab_sales.pos');const pos=new NewPOS();pos.setup();pos.dialog.add(Customer,{});const NewCustomer=dialogs.pop().component;assert.notEqual(NewCustomer,Customer);
 pos.dialog.add(Submit,{});const NewSubmit=dialogs.pop().component;let submit=new NewSubmit();submit.setup();submit.openCustomerLookup();assert.equal(dialogs.pop().component,NewCustomer);
 for(const status of [{state:'queued',replicated:false},{state:'completed',replicated:false},{state:'completed',replicated:true,local_id:23}]){
  const customer=new NewCustomer();customer.state={phone:'01000002621',name:'Customer',address:'Address',customer:null};customer.orm={call:async(_m,method)=>method==='master_options'?{enabled:true}:method==='pos_customer_create'?{request_id:'request'}:status,read:async()=>[{id:23,name:'Customer'}]};await customer.create();assert.equal(customer.state.customer?.id,status.replicated?23:undefined);
 }
 console.log('PASS UI POS dialog routing in both entry points; no fabricated IDs before replication');
})().catch(e=>{console.error(e);process.exit(1);});

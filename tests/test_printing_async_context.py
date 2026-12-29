from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__:
    from tests.source_path_support import ensure_source_path
else:
    from source_path_support import ensure_source_path

ensure_source_path()

from minimal_kanban.printing.web_async_context import PRINTING_ASYNC_CONTEXT_SCRIPT
from minimal_kanban.printing.web_module import PRINTING_WEB_MODULE_SCRIPT


def function_source(name: str) -> str:
    match = re.search(
        rf"^    (?:async )?function {re.escape(name)}\(.*?^    }}\n",
        PRINTING_WEB_MODULE_SCRIPT,
        re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise AssertionError(f"Missing emitted printing function: {name}")
    return match.group()


@unittest.skipUnless(shutil.which("node"), "Node.js is required")
class PrintingAsyncContextTests(unittest.TestCase):
    def run_javascript(self, script: str) -> None:
        result = subprocess.run(
            ["node"],
            input=script,
            text=True,
            capture_output=True,
            cwd=ROOT,
            timeout=15,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_template_source_edits_survive_preview_and_pending_iframe_reload(self) -> None:
        input_bindings_start = PRINTING_WEB_MODULE_SCRIPT.index(
            "    if (printEls.templateContent) printEls.templateContent.addEventListener('input'"
        )
        input_bindings_end = PRINTING_WEB_MODULE_SCRIPT.index(
            "    document.addEventListener('click'", input_bindings_start
        )
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card',templateEditor:{documentType:'invoice'}};
function element(extra={}){const listeners=new Map();return {...extra,
  addEventListener(name,fn){listeners.set(name,[...(listeners.get(name)||[]),fn]);},
  dispatch(name){for(const fn of listeners.get(name)||[]) fn();}};}
const editor=element({innerHTML:'<p>OLD</p>'});
const printEls={templateContent:element({value:'<p>OLD</p>',dataset:{dirty:'0'}}),
  templateVisualEditorFrame:{srcdoc:'',contentDocument:{getElementById:()=>editor}},
  templatePreviewMeta:{},templatePreviewFrame:{}};
const timers=new Map(),requests=[];let nextTimer=0,printTemplatePreviewTimer=null;
const window={setTimeout(fn){const id=++nextTimer;timers.set(id,fn);return id;},
  clearTimeout(id){timers.delete(id);}};
async function flushPreview(){const callbacks=[...timers.values()];timers.clear();
  callbacks.forEach(fn=>fn());await new Promise(resolve=>setImmediate(resolve));}
async function api(path,options){requests.push({path,options});return {documents:[{pages:[{html:'PREVIEW'}]}]};}
function repairOrderPrintRequestPayload(data){return data;}
function buildPrintTemplateEditorFallbackHtml(){return 'LOADING';}
function printFiniteNumber(value){return Number(value);}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + "\n".join(
                function_source(name)
                for name in (
                    "buildPrintTemplateVisualEditorHtml",
                    "renderPrintTemplateVisualEditor",
                    "schedulePrintTemplatePreview",
                    "syncPrintTemplateSourceFromVisualEditor",
                    "readPrintTemplateEditorContent",
                    "handlePrintTemplateVisualEditorLoad",
                    "previewCurrentPrintTemplate",
                )
            )
            + PRINTING_WEB_MODULE_SCRIPT[input_bindings_start:input_bindings_end]
            + """
(async()=>{
  handlePrintTemplateVisualEditorLoad();
  printEls.templateContent.value='<p>NEW SOURCE</p>';
  printEls.templateContent.dispatch('input');
  await flushPreview();
  assert.equal(requests.at(-1).options.body.template_overrides.invoice,'<p>NEW SOURCE</p>');
  assert.equal(printEls.templateContent.value,'<p>NEW SOURCE</p>');
  assert.equal(printEls.templateContent.dataset.dirty,'1');
  printEls.templateContent.dispatch('blur');
  assert.ok(printEls.templateVisualEditorFrame.srcdoc);
  assert.equal(editor.innerHTML,'<p>OLD</p>','iframe load is deliberately still pending');
  await previewCurrentPrintTemplate();
  assert.equal(requests.at(-1).options.body.template_overrides.invoice,'<p>NEW SOURCE</p>');
  handlePrintTemplateVisualEditorLoad();
  assert.equal(editor.innerHTML,'<p>NEW SOURCE</p>');
  editor.innerHTML='<p>VISUAL EDIT</p>';editor.dispatch('input');
  await flushPreview();
  assert.equal(printEls.templateContent.value,'<p>VISUAL EDIT</p>');
  assert.equal(requests.at(-1).options.body.template_overrides.invoice,'<p>VISUAL EDIT</p>');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_operation_request_tokens_and_editor_contexts_are_independent(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card',selectedDocumentIds:['invoice'],activeDocumentId:'invoice'};
let writes=0;async function api(){writes++;return {ok:true};}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + """
(async()=>{
  const first=capturePrintOperation('preview'),second=capturePrintOperation('preview');
  assert.equal(first.current(),false);assert.equal(second.current(),true);
  await assert.rejects(first.wait(Promise.resolve({})),{code:'stale_print_operation'});
  const edit=capturePrintOperation('',{template:true});invalidatePrintTemplateContext();
  assert.equal(edit.current(),false);assert.equal(second.current(),true);
  const selection=capturePrintOperation('',{selection:true});
  repairOrderPrintState.selectedDocumentIds=['repair_order'];assert.equal(selection.current(),false);
  assert.deepEqual(await second.request('/synthetic'),{ok:true});assert.equal(writes,1);
  invalidatePrintWorkspaceContext();assert.equal(second.current(),false);
  assert.throws(()=>second.request('/never-write'),{code:'stale_print_operation'});
  const viewer=capturePrintOperation();state.viewerStateGeneration++;
  assert.equal(viewer.current(),false);
  const card=capturePrintOperation();state.editingId='B';assert.equal(card.current(),false);
  for(const field of ['operatorSessionToken','cardEditingGeneration','cardHydrationSeq']){
    const context=capturePrintOperation();state[field]=(state[field]||0)+1;
    assert.equal(context.current(),false,field);
  }
  assert.equal(writes,1);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_template_preview_last_request_and_upload_editor_transition(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card',templateEditor:{documentType:'invoice',templateId:'old'}};
const printEls={templatePreviewMeta:{},templatePreviewFrame:{},templateName:{}};
const requests=[],loaded=[];let draft='old';
function api(){return new Promise((resolve,reject)=>requests.push({resolve,reject}));}
function readPrintTemplateEditorContent(){return draft;}
function repairOrderPrintRequestPayload(data){return data;}
function buildPrintTemplateEditorFallbackHtml(title,message){return message;}
function printFiniteNumber(value){return Number(value);}
function setStatus(){}
function loadPrintTemplateEditorContent(text){loaded.push(text);}
class HTMLInputElement{}
const PRINT_TEMPLATE_UPLOAD_MAX_SIZE_BYTES=262144;
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("previewCurrentPrintTemplate")
            + function_source("handlePrintTemplateUploadChange")
            + """
(async()=>{
  const first=previewCurrentPrintTemplate();draft='new';const second=previewCurrentPrintTemplate();
  requests[1].resolve({documents:[{pages:[{html:'NEW'}]}]});await second;
  requests[0].reject(new Error('obsolete failure'));await first;
  assert.equal(printEls.templatePreviewFrame.srcdoc,'NEW');
  const old=previewCurrentPrintTemplate();invalidatePrintTemplateContext();
  printEls.templatePreviewFrame.srcdoc='OTHER TEMPLATE';
  requests[2].resolve({documents:[{pages:[{html:'OLD'}]}]});await old;
  assert.equal(printEls.templatePreviewFrame.srcdoc,'OTHER TEMPLATE');
  let resolveFile;const input=new HTMLInputElement();input.value='old';
  input.files=[{size:10,name:'old.html',text:()=>new Promise(resolve=>resolveFile=resolve)}];
  const upload=handlePrintTemplateUploadChange({target:input});
  invalidatePrintTemplateContext();input.value='new-file';printEls.templateName.value='NEW';
  resolveFile('OBSOLETE');await upload;
  assert.deepEqual(loaded,[]);assert.equal(input.value,'new-file');assert.equal(printEls.templateName.value,'NEW');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_completion_session_rejects_same_card_counter_reuse_after_reset(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card',completionAct:{generation:1,cardId:'A'}};
const printEls={completionActModal:{classList:{contains:()=>true}}};
function completionActActiveCardId(){return state.editingId;}
function invalidateCompletionActEditorSession(){throw new Error('unexpected card change');}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("completionActEditorSessionSnapshot")
            + function_source("completionActEditorSessionIsCurrent")
            + """
const session=completionActEditorSessionSnapshot();assert.equal(completionActEditorSessionIsCurrent(session),true);
state.viewerStateGeneration++;repairOrderPrintState.completionAct={generation:1,cardId:'A'};
assert.equal(completionActEditorSessionIsCurrent(session),false);
const current=completionActEditorSessionSnapshot();invalidatePrintWorkspaceContext();
assert.equal(completionActEditorSessionIsCurrent(current),false);
"""
        )

    def test_pending_iframe_is_removed_without_print_on_viewer_reset(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'},repairOrderPrintState={mode:'card'};
const timers=new Map(),frames=[];let seq=0,prints=0,loadOnClose=true;
const window={setTimeout(fn){timers.set(++seq,fn);return seq;},clearTimeout(id){timers.delete(id);}};
const document={body:{appendChild(){}},createElement(){
  const frame={style:{},setAttribute(){},remove(){this.removed=true;}};
  frame.contentWindow={focus(){},print(){prints++;frame.contentWindow.onafterprint();}};
  frame.contentDocument={open(){},write(){},close(){if(loadOnClose)frame.onload();}};
  frames.push(frame);return frame;
}};
function fire(){const [id,fn]=timers.entries().next().value;timers.delete(id);fn();}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("runBrowserPrintHtml")
            + """
(async()=>{
  for(const waitingForLoad of [false,true]){
    loadOnClose=!waitingForLoad;
    const pending=runBrowserPrintHtml('<p>Synthetic</p>');
    const rejected=assert.rejects(pending,{code:'stale_print_operation'});
    state.viewerStateGeneration++;resetPrintAsyncContext();await rejected;
    assert.equal(frames.at(-1).removed,true);assert.equal(timers.size,0);assert.equal(prints,0);
  }
  loadOnClose=true;const normal=runBrowserPrintHtml('<p>Current</p>');fire();await normal;
  assert.equal(prints,1);while(timers.size)fire();assert.equal(frames.at(-1).removed,true);
  assert.equal(printFrameCancellations.size,0);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_obsolete_print_preview_never_falls_back_or_clears_new_job(self) -> None:
        self.run_javascript(
            """
const assert = require('node:assert/strict');
const state = {viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState = {workspace:{},mode:'card',templateEditor:{},isPrintRunning:false,previewByDocument:{repair_order:{}}};
const printEls = {printButton:{disabled:false},printerSelect:{value:'Synthetic printer'}};
let pending, settle, writes=0;
const statuses=[];
function completionActActiveCardId(){return state.editingId;}
function cancelPendingRepairOrderPrintPreview(){}
function refreshRepairOrderPrintPreview(){return pending;}
function repairOrderPrintSelectedIds(){return ['repair_order'];}
function runRepairOrderBrowserPrint(){return Promise.resolve();}
function repairOrderPrintRequestPayload(){return {card_id:state.editingId};}
async function api(){writes++;return {};}
function setStatus(message){statuses.push(message);}
function syncRepairOrderPrintPrinterState(){printEls.printButton.disabled=repairOrderPrintState.isPrintRunning;}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("runRepairOrderPrintJob")
            + """
(async()=>{
  for(const reject of [true,false]){
    pending=new Promise((resolve,fail)=>{settle=()=>reject?fail(new Error('old preview failed')):resolve({});});
    repairOrderPrintState.isPrintRunning=false;
    const old=runRepairOrderPrintJob();
    state.viewerStateGeneration++;state.editingId='B';
    repairOrderPrintState.workspace={};repairOrderPrintState.isPrintRunning=true;
    printEls.printButton.disabled=true;
    settle();await old;
    assert.equal(writes,0,'old operation must not send a new print request');
    assert.equal(repairOrderPrintState.isPrintRunning,true,'new job retains its flag');
    assert.equal(printEls.printButton.disabled,true);
    assert.deepEqual(statuses,[]);
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_selection_change_cancels_prepared_iframe_without_print_or_fallback(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={workspace:{},mode:'card',isPrintRunning:false,
  selectedDocumentIds:['repair_order'],activeDocumentId:'repair_order',
  previewByDocument:{repair_order:{pages:[{html:'ORDER'}]},completion_act:{pages:[{html:'ACT'}]}}};
const printEls={printButton:{disabled:false},printerSelect:{value:'Synthetic'}};
const timers=new Map(),frames=[],statuses=[];let seq=0,prints=0,writes=0,browserBlocked=false;
const window={setTimeout(fn){timers.set(++seq,fn);return seq;},clearTimeout(id){timers.delete(id);}};
const document={body:{appendChild(){}},createElement(){
  const frame={style:{},setAttribute(){},remove(){this.removed=true;}};
  frame.contentWindow={focus(){},print(){if(browserBlocked)throw new Error('browser blocked');
    prints++;frame.contentWindow.onafterprint();}};
  frame.contentDocument={open(){},write(html){frame.html=html;},close(){frame.onload();}};
  frames.push(frame);return frame;
}};
function fire(){const [id,fn]=timers.entries().next().value;timers.delete(id);fn();}
function cancelPendingRepairOrderPrintPreview(){}
async function refreshRepairOrderPrintPreview(){return true;}
function repairOrderPrintSelectedIds(){return repairOrderPrintState.selectedDocumentIds;}
function repairOrderPrintCombinedHtml(){return 'ORDER';}
function completionActCombinedHtml(pages){return pages.map(page=>page.html).join('');}
function repairOrderPrintRequestPayload(){return {card_id:state.editingId};}
async function api(){writes++;return {printer_name:'Synthetic'};}
function setStatus(message){statuses.push(message);}
function syncRepairOrderPrintPrinterState(){printEls.printButton.disabled=repairOrderPrintState.isPrintRunning;}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + "\n".join(
                function_source(name)
                for name in (
                    "runBrowserPrintHtml",
                    "requirePrintMoneyValid",
                    "runRepairOrderBrowserPrint",
                    "runRepairOrderPrintJob",
                    "runCompletionActBrowserPrint",
                )
            )
            + """
(async()=>{
  for(const selected of ['repair_order','completion_act']){
    for(const change of [()=>repairOrderPrintState.selectedDocumentIds=['invoice'],
                         ()=>repairOrderPrintState.activeDocumentId='invoice']){
      repairOrderPrintState.selectedDocumentIds=[selected];repairOrderPrintState.activeDocumentId=selected;
      const pending=runRepairOrderPrintJob();await new Promise(resolve=>setImmediate(resolve));
      assert.equal(frames.at(-1).html,selected==='completion_act'?'ACT':'ORDER');
      change();fire();await pending;
      assert.equal(prints,0,'stale selection must never reach frame.print');
      assert.equal(writes,0,'stale browser printing must not fall back to a server printer');
      assert.equal(frames.at(-1).removed,true);assert.equal(timers.size,0);
      assert.equal(repairOrderPrintState.isPrintRunning,false);assert.equal(printEls.printButton.disabled,false);
      assert.equal(printFrameCancellations.size,0);assert.deepEqual(statuses,[]);
    }
  }
  repairOrderPrintState.selectedDocumentIds=['completion_act'];repairOrderPrintState.activeDocumentId='completion_act';
  const current=runRepairOrderPrintJob();await new Promise(resolve=>setImmediate(resolve));fire();await current;
  assert.equal(prints,1);assert.equal(writes,0);while(timers.size)fire();
  const editor=runCompletionActBrowserPrint({pages:[{html:'EDITOR ACT'}]});
  assert.equal(frames.at(-1).html,'EDITOR ACT');fire();await editor;
  assert.equal(prints,2);while(timers.size)fire();
  browserBlocked=true;
  const fallback=runRepairOrderPrintJob();await new Promise(resolve=>setImmediate(resolve));fire();await fallback;
  assert.equal(writes,1,'current browser failure retains server fallback');
  assert.equal(repairOrderPrintState.isPrintRunning,false);assert.equal(printFrameCancellations.size,0);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_print_job_releases_only_its_flag_and_preserves_current_fallback(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={workspace:{},mode:'card',selectedDocumentIds:['invoice'],activeDocumentId:'invoice',isPrintRunning:false,previewByDocument:{invoice:{}}};
const printEls={printerSelect:{value:'Synthetic'},printButton:{disabled:false}};
let pending,settle,writes=0,browserFailure=false;const statuses=[];
function cancelPendingRepairOrderPrintPreview(){}
function refreshRepairOrderPrintPreview(){return pending;}
function repairOrderPrintSelectedIds(){return ['invoice'];}
function runRepairOrderBrowserPrint(){return browserFailure?Promise.reject(new Error('browser blocked')):Promise.resolve();}
function repairOrderPrintRequestPayload(){return {card_id:state.editingId};}
async function api(){writes++;return {printer_name:'Synthetic'};}
function setStatus(message){statuses.push(message);}
function syncRepairOrderPrintPrinterState(){printEls.printButton.disabled=repairOrderPrintState.isPrintRunning;}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("runRepairOrderPrintJob")
            + """
(async()=>{
  repairOrderPrintState.isWorkspaceLoading=true;pending=Promise.resolve({});
  await runRepairOrderPrintJob();assert.equal(writes,0);assert.equal(repairOrderPrintState.isPrintRunning,false);
  repairOrderPrintState.isWorkspaceLoading=false;
  for(const change of [()=>state.editingId+='B',()=>invalidatePrintWorkspaceContext(),()=>repairOrderPrintState.activeDocumentId+='X']){
    pending=new Promise(resolve=>settle=resolve);const old=runRepairOrderPrintJob();
    change();settle({});await old;
    assert.equal(writes,0);assert.equal(repairOrderPrintState.isPrintRunning,false);assert.deepEqual(statuses,[]);
  }
  pending=Promise.resolve({});browserFailure=true;
  await runRepairOrderPrintJob();assert.equal(writes,1);assert.equal(repairOrderPrintState.isPrintRunning,false);
  assert.equal(printEls.printButton.disabled,false);assert.equal(statuses.length,1);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_completion_editor_close_or_edit_cancels_prepared_iframe(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card',completionAct:{generation:1,cardId:'A',editRevision:0,
  preview:{pages:[{html:'ACT'}],money_validation:{valid:true}}}};
let modalOpen=true,seq=0,prints=0;const timers=new Map(),frames=[],statuses=[];
const printEls={completionActModal:{classList:{contains:()=>modalOpen}},
  completionActPrintButton:{disabled:false},completionActFooterMeta:{textContent:''}};
const window={setTimeout(fn){timers.set(++seq,fn);return seq;},clearTimeout(id){timers.delete(id);}};
const document={body:{appendChild(){}},createElement(){
  const frame={style:{},setAttribute(){},remove(){this.removed=true;}};
  frame.contentWindow={focus(){},print(){prints++;frame.contentWindow.onafterprint();}};
  frame.contentDocument={open(){},write(html){frame.html=html;},close(){frame.onload();}};
  frames.push(frame);return frame;
}};
function fire(){const [id,fn]=timers.entries().next().value;timers.delete(id);fn();}
function completionActActiveCardId(){return state.editingId;}
function invalidateCompletionActEditorSession(){throw new Error('unexpected card change');}
function cancelPendingCompletionActPreview(){}
async function refreshCompletionActPreview(){return repairOrderPrintState.completionAct.preview;}
function completionActCombinedHtml(pages){return pages.map(page=>page.html).join('');}
function setStatus(message){statuses.push(message);}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + "\n".join(
                function_source(name)
                for name in (
                    "completionActEditorSessionSnapshot",
                    "completionActEditorSessionIsCurrent",
                    "runBrowserPrintHtml",
                    "requirePrintMoneyValid",
                    "runCompletionActBrowserPrint",
                    "printCompletionAct",
                )
            )
            + """
(async()=>{
  for(const change of [()=>{modalOpen=false;},
                       ()=>repairOrderPrintState.completionAct.generation++,
                       ()=>repairOrderPrintState.completionAct.editRevision++]){
    modalOpen=true;printEls.completionActPrintButton.disabled=false;
    const pending=printCompletionAct();await new Promise(resolve=>setImmediate(resolve));
    assert.equal(frames.at(-1).html,'ACT');assert.equal(printEls.completionActPrintButton.disabled,true);
    change();fire();await pending;
    assert.equal(prints,0,'obsolete editor content must never reach frame.print');
    assert.equal(frames.at(-1).removed,true);assert.equal(timers.size,0);
    assert.equal(printFrameCancellations.size,0);assert.deepEqual(statuses,[]);
  }
  assert.equal(printEls.completionActPrintButton.disabled,false,'editing must not leave the button blocked');
  const normal=printCompletionAct();await new Promise(resolve=>setImmediate(resolve));fire();await normal;
  assert.equal(prints,1);assert.equal(statuses.length,1);assert.equal(printEls.completionActPrintButton.disabled,false);
  while(timers.size)fire();assert.equal(frames.at(-1).removed,true);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_workspace_card_preparation_and_inspection_failure_keep_current_editor(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:''};
const repairOrderPrintState={workspace:null,mode:'card'};
const printEls={modal:{classList:{add(){}}},inspectionSheetAutofillButton:{disabled:false},inspectionSheetFooterMeta:{textContent:''}};
const requests=[],applied=[],statuses=[];let prepare;
function requireRepairOrderCardId(){return prepare;}
function completionActActiveCardId(){return state.editingId;}
function syncRepairOrderPrintMode(){}
function readRepairOrderFromForm(){return {};}
function api(path,options){return new Promise((resolve,reject)=>requests.push({path,options,resolve,reject}));}
function applyRepairOrderPrintWorkspace(data){applied.push(data);repairOrderPrintState.workspace=data;}
function refreshRepairOrderPrintPreview(){return Promise.resolve({});}
function repairOrderPrintRequestPayload(data){return data;}
function applyInspectionSheetFormToInputs(data){applied.push(data);}
function readInspectionSheetFormFromInputs(){return {};}
function blankInspectionSheetForm(){return {};}
function setStatus(message){statuses.push(message);}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("loadRepairOrderPrintWorkspace")
            + function_source("autofillInspectionSheetFormDraft")
            + """
(async()=>{
  let ready;prepare=new Promise(resolve=>ready=resolve);
  const loading=loadRepairOrderPrintWorkspace();
  state.editingId='created';ready('created');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests.length,1);assert.equal(requests[0].options.body.card_id,'created');
  requests[0].resolve({card_id:'created'});await loading;
  assert.deepEqual(applied,[{card_id:'created'}]);
  repairOrderPrintState.inspectionSheetDraftRevision='1'.repeat(64);
  const old=autofillInspectionSheetFormDraft();
  assert.equal(requests[1].options.body.expected_draft_revision,'1'.repeat(64));
  invalidatePrintInspectionContext();
  assert.equal(repairOrderPrintState.inspectionSheetDraftRevision,null);
  printEls.inspectionSheetFooterMeta.textContent='NEW EDITOR';printEls.inspectionSheetAutofillButton.disabled=true;
  requests[1].reject(new Error('old failed'));await old;
  assert.equal(printEls.inspectionSheetFooterMeta.textContent,'NEW EDITOR');
  assert.equal(printEls.inspectionSheetAutofillButton.disabled,true);assert.deepEqual(statuses,[]);
  prepare=new Promise(resolve=>ready=resolve);const obsolete=loadRepairOrderPrintWorkspace();
  const rejected=assert.rejects(obsolete,{code:'stale_print_operation'});
  state.viewerStateGeneration++;state.editingId='other';ready('created');await rejected;
  assert.equal(requests.length,2,'stale preparation must not start another request');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_prepared_workspace_read_is_applied_only_for_its_current_card(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};}
const state={viewerStateGeneration:0,editingId:'A',activeCard:{id:'A'}};
const repairOrderPrintState={workspace:null,mode:'card',selectedDocumentIds:[],activeDocumentId:''};
const opened=[],applied=[],statuses=[],requests=[];let previews=0;
const printEls={modal:{classList:{add:name=>opened.push(name)}}};
function requireRepairOrderCardId(){return state.editingId;}
function completionActActiveCardId(){return state.editingId;}
function syncRepairOrderPrintMode(){}
function readRepairOrderFromForm(){throw new Error('prepared path reread the form');}
function api(path,options){requests.push({path,options});return Promise.resolve({unexpected:true});}
function applyRepairOrderPrintWorkspace(data){applied.push(data);repairOrderPrintState.workspace=data;}
function refreshRepairOrderPrintPreview(){previews++;return Promise.resolve({});}
function setStatus(message,isError){statuses.push({message,isError});}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("loadRepairOrderPrintWorkspace")
            + function_source("openRepairOrderPrintWorkspace")
            + """
(async()=>{
  let task=deferred(),current=true;
  const prepared={cardId:'A',isCurrent:()=>current,promise:task.promise};
  const opening=openRepairOrderPrintWorkspace(prepared);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests.length,0);assert.equal(previews,0,'preview must wait for workspace data');
  task.resolve({card_id:'A',documents:[{id:'repair_order'}]});await opening;
  assert.equal(applied.length,1);assert.deepEqual(opened,['is-open']);assert.equal(previews,1);

  task=deferred();current=true;
  const stale={cardId:'A',isCurrent:()=>current,promise:task.promise};
  const obsolete=openRepairOrderPrintWorkspace(stale);await new Promise(resolve=>setImmediate(resolve));
  current=false;task.resolve({card_id:'A',private_marker:'stale'});await obsolete;
  assert.equal(applied.length,1);assert.deepEqual(opened,['is-open']);assert.equal(previews,1);
  assert.equal(statuses.length,0);

  task=deferred();current=true;
  const failed={cardId:'A',isCurrent:()=>current,promise:task.promise};
  const rejected=openRepairOrderPrintWorkspace(failed);await new Promise(resolve=>setImmediate(resolve));
  task.reject(new Error('workspace failed'));await rejected;
  assert.equal(requests.length,0,'prepared error retried the workspace request');
  assert.equal(applied.length,1);assert.equal(previews,1);assert.equal(statuses.length,1);
  assert.match(statuses[0].message,/workspace failed/);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_all_emitted_async_printing_requests_use_operation_guards(self) -> None:
        names = re.findall(r"^    async function (\w+)\(", PRINTING_WEB_MODULE_SCRIPT, re.MULTILINE)
        self.assertEqual(len(names), 26)
        for name in names:
            with self.subTest(name=name):
                source = function_source(name)
                self.assertIn("capturePrintOperation(", source)
                self.assertNotIn("await api(", source)
                self.assertNotRegex(source, r"await (?!operation\.)(?:[\w.]+)\(")

    def test_inspection_sheet_action_does_not_report_error_into_a_new_editor(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card'};
const statuses=[];
function setStatus(...status){statuses.push(status);}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + """
(async()=>{
  let rejectOld;
  const footer={textContent:'new editor'};
  const pending=runInspectionSheetAction(()=>new Promise((_,reject)=>{rejectOld=reject;}),footer);
  invalidatePrintInspectionContext();
  rejectOld(new Error('old save failed'));
  await pending;
  assert.equal(footer.textContent,'new editor');
  assert.deepEqual(statuses,[]);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

    def test_autofill_keeps_saved_form_when_rendering_the_preview_fails(self) -> None:
        self.run_javascript(
            """
const assert=require('node:assert/strict');
const state={viewerStateGeneration:0,editingId:'A'};
const repairOrderPrintState={mode:'card',previewByDocument:{inspection_sheet:{},invoice:{}}};
const printEls={inspectionSheetFooterMeta:{},inspectionSheetAutofillButton:{disabled:false}};
const statuses=[],applied=[];
let renders=0,draft={},nextDraft=null;
function setStatus(...status){statuses.push(status);}
function applyInspectionSheetFormToInputs(form){applied.push(form);}
function blankInspectionSheetForm(){return {findings:''};}
function repairOrderPrintRequestPayload(data){return data;}
function readInspectionSheetFormFromInputs(){return draft;}
async function api(path,{body}){
  assert.equal(body.expected_draft_revision,(nextDraft?'2':'1').repeat(64));
  if(nextDraft) draft=nextDraft;
  return {card_id:'A',document_type:'inspection_sheet',form:{findings:'Saved form'},
          meta:{draft_revision:(nextDraft?'3':'2').repeat(64)}};
}
async function refreshRepairOrderPrintPreview(){return null;}
function renderRepairOrderPrintPreview(){renders++;}
"""
            + PRINTING_ASYNC_CONTEXT_SCRIPT
            + function_source("autofillInspectionSheetFormDraft")
            + """
(async()=>{
  repairOrderPrintState.inspectionSheetDraftRevision='1'.repeat(64);
  const receipt={card_id:'A',document_type:'inspection_sheet',form:{findings:'Saved form'},
                 meta:{draft_revision:'9'.repeat(64)}};
  for(const change of [{card_id:'B'},{form:{}},{meta:{}},{document_type:'invoice'}]){
    assert.throws(()=>rememberInspectionSheetDraft({...receipt,...change}),/подтвердить/);
    assert.equal(currentInspectionSheetRevision(),'1'.repeat(64));
  }
  await autofillInspectionSheetFormDraft();
  assert.equal(repairOrderPrintState.inspectionSheetDraftRevision,'2'.repeat(64));
  assert.deepEqual(applied,[{findings:'Saved form'}]);
  assert.deepEqual(repairOrderPrintState.previewByDocument,{invoice:{}});
  const message='Автозаполнение сохранено. Предпросмотр не обновился.';
  assert.equal(printEls.inspectionSheetFooterMeta.textContent,message);
  assert.deepEqual(statuses,[[message,true]]);
  assert.equal(printEls.inspectionSheetAutofillButton.disabled,false);
  assert.equal(renders,1);
  nextDraft={findings:'Later local draft'};
  await autofillInspectionSheetFormDraft();
  assert.equal(repairOrderPrintState.inspectionSheetDraftRevision,'3'.repeat(64));
  assert.deepEqual(applied,[{findings:'Saved form'}]);
  assert.equal(draft.findings,'Later local draft');
  assert.equal(printEls.inspectionSheetFooterMeta.textContent,
    'Автозаполнение сохранено. Новые изменения ещё не сохранены. Предпросмотр не обновился.');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        )

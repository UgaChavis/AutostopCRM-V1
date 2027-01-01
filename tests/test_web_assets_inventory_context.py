from __future__ import annotations

import shutil
import subprocess
import unittest

from tests.web_asset_function_support import functions, read_board_source


@unittest.skipUnless(shutil.which("node"), "Node.js is required")
class InventoryContextRegressionTests(unittest.TestCase):
    def run_node(self, definitions: str, body: str) -> None:
        script = (
            """
const watchdog=setTimeout(()=>{throw new Error('scenario did not complete');},2000);
(async()=>{
const assert = require('node:assert/strict');
const state = {viewerStateGeneration:0, operatorSessionToken:'A', inventoryItems:[], inventoryQuery:'',
 boardMutationGeneration:0,
 inventoryActiveId:'', repairOrderInventorySelectedId:'', inventoryLoaded:false,
 inventoryMovementsLoading:false, inventoryMovementsLoaded:false, editingId:'card-A', cardHydrationSeq:0};
const els = {inventoryModal:{}, repairOrderInventoryIssueButton:{}, repairOrderInventoryReturnButton:{}};
const calls=[], statuses=[], modalCalls=[];
function deferred() {let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};}
function api(path, options) {const task=deferred();calls.push({path,options,...task});return task.promise;}
function renderInventoryItems() {} function renderInventory() {} function renderInventoryForm() {}
function renderInventoryMovements() {} function renderMobileInventoryMovements() {}
function renderRepairOrderInventoryPanel() {}
function inventoryStatus(...args) {statuses.push(args);} function setStatus(...args) {statuses.push(args);}
function cardVehicleNumbersCanSave() {return true;}
function cardVehicleTextCanSave() {return true;}
function cardTextCanSave() {return true;}
function cardMileageCanSave() {return true;}
function repairOrderIsoFieldsValid() {return true;}
function maybeOpenModal(...args) {modalCalls.push(args);}
function inventoryItemById(id) {return state.inventoryItems.find(item=>item.id===id);}
function inventoryItemId(item) {return item?.id || '';}
function inventoryPayloadFromForm() {return {name:'item',actor_name:state.operatorSessionToken};}
function activeInventoryItem() {return {id:state.inventoryActiveId};}
function inventoryFormRefs() {return {replenishQuantity:{value:'1'}};}
function repairOrderParseNumber(value) {return Number(value);}
function upsertInventoryItem(item) {state.inventoryItems=[item];}
function invalidateInventoryMovements() {}
function selectedRepairOrderInventoryItem() {return {id:'item',quantity:5};}
function repairOrderInventoryQuantity() {return {raw:'1',parsed:1};}
function inventoryItemQuantityNumber() {return 5;}
function inventoryDisplayQuantity() {return '5';}
function repairOrderInventoryTargetRowIndex() {return 0;}
function repairOrderInventorySelectedMovementId() {return 'movement';}
function repairOrderResponseCard(data) {return data.card;}
function applyRepairOrderCardUpdate() {} function readRepairOrderFromForm() {return {};}
function syncRepairOrderTotals() {} function syncRepairOrderSaveDirtyState() {}
function renderRepairOrderTags() {} function syncRepairOrderEditingState() {}
function inventoryMaterialResponse(cardId='card-A',kind='write_off') {
 return {item:{id:'item',quantity:'4'},movement:{id:'new-movement',kind,item_id:'item',card_id:cardId,related_movement_id:kind==='return'?'movement':'',quantity:'1',repair_order_row_index:0},
  card:{id:cardId,repair_order:{materials:[]}},repair_order:{materials:[]},meta:{row_index:0}};
}
function setCardSaveInteractionLocked() {}
function applySavedCardLocalPatch() {} function rememberCardModalCleanState() {}
global.window={setTimeout,clearTimeout,crypto:require('node:crypto').webcrypto};
"""
            + read_board_source("inventory_edit_state.js")
            + definitions
            + "\n"
            + body
            + "\n})().then(()=>clearTimeout(watchdog),error=>{clearTimeout(watchdog);console.error(error);process.exitCode=1;});"
        )
        result = subprocess.run(
            ["node"], input=script, text=True, encoding="utf-8", capture_output=True, timeout=15
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def inventory_functions(self, *names: str) -> str:
        return (
            functions("app_main_before_printing.js", "captureCardEditingContext")
            + read_board_source("inventory_material_state.js")
            + functions("inventory_reference.js", "inventoryAsyncContext", "readInventoryItems")
            + functions(
                "inventory_workspace.js",
                "mutateInventoryMaterial",
                "scheduleInventorySearch",
                *names,
            )
        )

    def test_material_rehydration_restores_date_value_and_its_initial_baseline(self) -> None:
        self.run_node(
            self.inventory_functions(),
            """
const field={value:'2026-11-04T05:31:00+07:00',checked:false,dataset:{initialDate:'2026-11-04T05:30:00+07:00'}};
els.repairOrderModal={querySelectorAll(){return [field];}};
els.repairOrderInventoryPanel={contains(){return false;}};
els.repairOrderWorksBody={children:[],replaceChildren(){}};
els.repairOrderMaterialsBody={children:[],replaceChildren(){}};
state.activeCard={id:'card-A',repair_order:{materials:[]}};
const draft=captureInventoryMaterialDraft();
applyRepairOrderCardUpdate=()=>{field.value='server-value';field.dataset.initialDate='server-value';};
applyInventoryMaterialCard({card:{id:'card-A',repair_order:{materials:[]}}},draft,{});
assert.equal(field.value,'2026-11-04T05:31:00+07:00');
assert.equal(field.dataset.initialDate,'2026-11-04T05:30:00+07:00');
""",
        )

    def test_inventory_read_latest_request_and_viewer_own_success_and_error(self) -> None:
        self.run_node(
            self.inventory_functions("loadInventoryItems"),
            """
const old = loadInventoryItems(true,{query:'old'});
const latest = loadInventoryItems(true,{query:'latest'});
calls[1].resolve({items:[{id:'latest'}]});await latest;
calls[0].resolve({items:[{id:'old'}]});await old;
assert.equal(state.inventoryItems[0].id,'latest');
const stale = loadInventoryItems(true);
state.viewerStateGeneration++;state.operatorSessionToken='B';
const current = loadInventoryItems(true);
calls[3].resolve({items:[{id:'B'}]});await current;
const renders=modalCalls.length;
calls[2].reject(new Error(''));await stale;
assert.equal(state.inventoryLoaded,true);assert.equal(state.inventoryItems[0].id,'B');
assert.equal(modalCalls.length,renders);assert.deepEqual(statuses,[]);
""",
        )

    def test_full_inventory_render_updates_each_surface_once(self) -> None:
        self.run_node(
            functions(
                "inventory_workspace.js",
                "renderInventory",
                "renderInventoryItems",
                "renderMobileInventory",
            ),
            """
function inventoryFilteredItems(){return [];} function renderInventoryWorkspace(){}
const renders=[];
const trackedElement=()=>{let html='';return {get innerHTML(){return html;},set innerHTML(value){html=value;}};};
els.inventoryTableBody=trackedElement();els.mobileInventoryItemsList=trackedElement();
renderInventoryWorkspace=()=>renders.push('workspace');
renderInventoryMovements=()=>renders.push('desktop movements');
renderMobileInventoryMovements=()=>renders.push('mobile movements');
renderInventoryForm=()=>renders.push('form');
renderRepairOrderInventoryPanel=()=>renders.push('repair-order panel');
renderInventory();
assert.deepEqual(renders.sort(),[
 'desktop movements','form','mobile movements','repair-order panel','workspace'
].sort());
assert.match(els.inventoryTableBody.innerHTML,/ЗАГРУЖАЮ СКЛАД/);
assert.match(els.mobileInventoryItemsList.innerHTML,/СКЛАД ЗАГРУЖАЕТСЯ/);
""",
        )

    def test_mobile_inventory_entry_refreshes_form_after_material_selection(self) -> None:
        self.run_node(
            functions(
                "app_main_before_printing.js",
                "renderMobileShell",
                "clearMobileRepairOrdersSearch",
                "setMobileView",
            )
            + functions(
                "inventory_workspace.js",
                "inventoryItemId",
                "inventoryItemById",
                "activeInventoryItem",
                "inventoryDecimalText",
                "inventorySearchMatches",
                "inventoryFormRefs",
                "syncInventoryForm",
                "renderInventoryForm",
                "inventoryPayloadFromForm",
                "selectRepairOrderInventoryItem",
                "renderMobileInventory",
            ),
            """
const document={querySelectorAll(){return [];}};
function normalizeMobileView(view){return view;}
function claimMobileMorePanelIntent(){} function renderMobileStatus(){}
function renderInventoryQuickState(){} function inventoryRowHtml(item){return item.id;}
function loadInventoryItems(){throw new Error('loaded inventory should not be fetched again');}
let movementLoads=0;function loadInventoryMovements(){movementLoads++;}
els.mobileAppShell={dataset:{},contains(){return true;}};
els.mobileInventoryItemsList={innerHTML:''};
for(const suffix of ['NameInput','CatalogInput','UnitSelect','QuantityInput',
  'ReplenishQuantityInput','CostPriceInput','SalePriceInput']){
  els['mobileInventory'+suffix]={value:''};
}
els.mobileInventorySaveButton={};els.mobileInventoryReplenishButton={};
Object.assign(state,{mobileLite:true,mobileView:'inventory',inventoryLoaded:true,
  inventoryActiveId:'A',inventorySaving:false,actor:'synthetic',inventoryItems:[
    {id:'A',name:'Part A',catalog_number:'SKU-A',unit:'шт',quantity:1,cost_price:10,sale_price:20,updated_at:'vA'},
    {id:'B',name:'Part B',catalog_number:'SKU-B',unit:'л',quantity:3,cost_price:30,sale_price:40,updated_at:'vB'}]});
renderInventoryForm();
assert.equal(els.mobileInventoryNameInput.value,'Part A');
state.mobileView='repair-orders';
selectRepairOrderInventoryItem('B');
assert.equal(state.inventoryActiveId,'B');
assert.equal(els.mobileInventoryNameInput.value,'Part A');
let formRenders=0;const renderForm=renderInventoryForm;
renderInventoryForm=()=>{formRenders++;renderForm();};
setMobileView('inventory');
assert.equal(els.mobileInventoryNameInput.value,'Part B');
assert.equal(els.mobileInventoryQuantityInput.value,'3');
assert.equal(formRenders,1);
assert.equal(movementLoads,1);
assert.deepEqual(inventoryPayloadFromForm(),{
  item_id:'B',expected_updated_at:'vB',name:'Part B',catalog_number:'SKU-B',unit:'л',
  cost_price:'30',sale_price:'40',actor_name:'synthetic',source:'ui'});
""",
        )

    def test_movement_item_name_index_preserves_lookup_and_fallback(self) -> None:
        self.run_node(
            functions(
                "inventory_workspace.js",
                "inventoryItemId",
                "inventoryItemById",
                "inventoryMovementItemName",
            ),
            """
state.inventoryItems=[{id:' item-A ',name:'First match'},{id:'item-A',name:'Duplicate'}];
const index=new Map();for(const item of state.inventoryItems){const id=inventoryItemId(item);if(id&&!index.has(id))index.set(id,item);}
assert.equal(inventoryMovementItemName({item_id:'item-A'},index),'First match');
assert.equal(inventoryMovementItemName({item_id:' missing ',item_name:'Saved name'},index),'Saved name');
assert.equal(inventoryMovementItemName({item_id:' missing '},index),' missing ');
""",
        )

    def test_inventory_movement_stale_finally_does_not_clear_new_loading(self) -> None:
        self.run_node(
            self.inventory_functions("loadInventoryMovements"),
            """
const old=loadInventoryMovements();
state.viewerStateGeneration++;state.operatorSessionToken='B';state.inventoryMovementsLoading=false;
const current=loadInventoryMovements();
calls[0].reject(new Error(''));await old;
assert.equal(state.inventoryMovementsLoading,true);assert.deepEqual(statuses,[]);
calls[1].resolve({movements:[{id:'B'}]});await current;
assert.equal(state.inventoryMovementsLoading,false);assert.equal(state.inventoryMovements[0].id,'B');
""",
        )

    def test_inventory_movement_completion_renders_each_surface_once(self) -> None:
        self.run_node(
            self.inventory_functions("loadInventoryMovements"),
            """
for(const rejected of [false,true]) {
 state.inventoryMovements=[];state.inventoryMovementsLoaded=false;statuses.length=0;
 const renders=[];
 renderInventoryMovements=()=>renders.push(['desktop',state.inventoryMovementsLoading]);
 renderMobileInventoryMovements=()=>renders.push(['mobile',state.inventoryMovementsLoading]);
 const pending=loadInventoryMovements();
 assert.deepEqual(renders,[['desktop',true],['mobile',true]]);
 if(rejected)calls.at(-1).reject(new Error('current failure'));
 else calls.at(-1).resolve({movements:[{id:'current'}]});
 await pending;
 assert.deepEqual(renders,[['desktop',true],['mobile',true],['desktop',false],['mobile',false]]);
 assert.equal(state.inventoryMovementsLoaded,!rejected);
 assert.deepEqual(state.inventoryMovements,rejected?[]:[{id:'current'}]);
 assert.equal(statuses.length,rejected?2:0);
}
""",
        )

    def test_inventory_save_stale_result_does_not_fetch_or_clear_new_pending(self) -> None:
        self.run_node(
            self.inventory_functions("saveInventoryItem", "loadInventoryItems"),
            """
const old=saveInventoryItem();
state.viewerStateGeneration++;state.operatorSessionToken='B';state.inventorySaving=false;
const current=saveInventoryItem();
calls[0].resolve({item:{id:'old'}});await old;
assert.equal(calls.length,2);assert.equal(state.inventorySaving,true);assert.deepEqual(state.inventoryItems,[]);
calls[1].reject(Object.assign(new Error('current failure'), {status:422}));await current;
assert.equal(state.inventorySaving,false);
""",
        )

    def test_inventory_receipt_checks_the_posted_quantity_without_rounding(self) -> None:
        self.run_node(
            self.inventory_functions(),
            """
const path='/api/replenish_inventory_item';
const body={item_id:'item',expected_updated_at:'before',quantity:'2,500',sale_price:'0100.00'};
const item={id:'item',updated_at:'after',sale_price:'100'};
const movement={id:'move',kind:'incoming',item_id:'item',quantity:'2.5',quantity_delta:'2.5'};
const check=(posted=body,m=movement)=>inventoryWriteConfirmed(path,posted,{item,movement:m});
assert.equal(check(),true);
assert.equal(check({...body,quantity:'25e-1'}),true);
assert.equal(check({...body,quantity:'2.5000000000000000000001'}),false);
assert.equal(check({...body,sale_price:'100.0000000000000000000001'}),false);
for(const change of [{id:''},{item_id:'other'},{kind:'return'},{quantity:'22.5'},{quantity_delta:'-2.5'}]){
 assert.equal(check(body,{...movement,...change}),false);
}
const zero={name:'new',unit:'шт',catalog_number:'',quantity:'0',cost_price:'0',sale_price:'1'};
const created={item:{...zero,id:'new',updated_at:'fresh'},meta:{created:true},movement:null};
assert.equal(inventoryWriteConfirmed('/api/save_inventory_item',zero,created),true);
assert.equal(inventoryWriteConfirmed('/api/save_inventory_item',{...zero,name:'other'},created),false);
assert.equal(inventoryWriteConfirmed('/api/save_inventory_item',{...zero,quantity:'1'},created),false);
for(const status of [408,429,500])assert.equal(inventoryWriteRejected({status}),false);
assert.equal(inventoryWriteRejected({status:422,code:'invalid_json'}),false);
assert.equal(inventoryWriteRejected({status:422,code:'validation_error'}),true);
""",
        )

    def test_inventory_edit_payload_contains_observed_revision(self) -> None:
        self.run_node(
            functions("inventory_workspace.js", "inventoryPayloadFromForm"),
            """
state.inventoryActiveId='item';state.inventoryItems=[{id:'item',updated_at:'observed'}];
inventoryFormRefs=()=>({name:{value:'edited'}});
assert.equal(inventoryPayloadFromForm().expected_updated_at,'observed');
state.inventoryActiveId='';assert.equal(inventoryPayloadFromForm().expected_updated_at,undefined);
""",
        )

    def test_replenishment_captures_price_draft_before_pending_render(self) -> None:
        self.run_node(
            self.inventory_functions("replenishInventoryItem"),
            """
state.inventoryActiveId='item';
const refs={replenishQuantity:{value:'2'},costPrice:{value:'125'},salePrice:{value:'175'}};
inventoryFormRefs=()=>refs;activeInventoryItem=()=>({id:'item',updated_at:'observed'});
renderInventoryForm=()=>{refs.costPrice.value='100';refs.salePrice.value='150';};
const pending=replenishInventoryItem();
assert.equal(calls[0].options.body.cost_price,'125');
assert.equal(calls[0].options.body.sale_price,'175');
assert.equal(calls[0].options.body.expected_updated_at,'observed');
calls[0].reject(Object.assign(new Error('simulated rejection'), {status:422}));await pending;
""",
        )

    def test_material_write_uses_captured_card_and_item_revisions(self) -> None:
        self.run_node(
            self.inventory_functions("writeOffInventoryItem", "returnInventoryMovement"),
            """
let prepare=deferred();function requireRepairOrderCardId(){return prepare.promise;}
async function loadInventoryItems(){return {items:[]};}async function refreshRepairOrdersListAfterMutation(){}
selectedRepairOrderInventoryItem=()=>({id:'item',quantity:5,updated_at:'item-observed'});
state.activeCard={id:'card-A',updated_at:'card-observed'};
const write=writeOffInventoryItem();
state.activeCard={id:'card-A',updated_at:'newer-card'};
prepare.resolve('card-A');await Promise.resolve();
assert.equal(calls[0].options.body.expected_card_updated_at,'card-observed');
assert.equal(calls[0].options.body.expected_updated_at,'item-observed');
calls[0].reject(Object.assign(new Error('conflict'),{status:409}));await write;
prepare=deferred();const returned=returnInventoryMovement();prepare.resolve('card-A');await Promise.resolve();
assert.equal(calls[1].options.body.expected_card_updated_at,'newer-card');
calls[1].resolve(inventoryMaterialResponse('card-A','return'));await returned;
""",
        )

    def test_inventory_write_never_continues_after_old_card_preparation(self) -> None:
        self.run_node(
            self.inventory_functions("writeOffInventoryItem", "returnInventoryMovement"),
            """
let prepared=deferred();function requireRepairOrderCardId() {return prepared.promise;}
async function loadInventoryItems() {} async function refreshRepairOrdersListAfterMutation() {}
api=async function(path) {calls.push({path});return {};};
for(const action of [writeOffInventoryItem,returnInventoryMovement]) {
 state.inventoryMaterialSaving=false;state.editingId='card-A';prepared=deferred();const old=action();
 state.viewerStateGeneration++;state.operatorSessionToken='B';state.editingId='card-B';
 prepared.resolve('card-A');await old;
}
assert.deepEqual(calls,[]);assert.deepEqual(statuses,[]);
""",
        )

    def test_inventory_replenish_old_finally_cannot_clear_new_save(self) -> None:
        self.run_node(
            self.inventory_functions("replenishInventoryItem", "loadInventoryItems"),
            """
state.inventoryActiveId='item';const old=replenishInventoryItem();
state.viewerStateGeneration++;state.inventorySaving=false;
const current=replenishInventoryItem();calls[0].reject(new Error('old failure'));await old;
assert.equal(state.inventorySaving,true);assert.deepEqual(statuses,[]);assert.equal(calls.length,2);
calls[1].resolve({item:{id:'item',updated_at:'new'},
 movement:{id:'move',item_id:'item',kind:'incoming',quantity:'1',quantity_delta:'1'}});
await Promise.resolve();await Promise.resolve();
assert.equal(calls.length,3);calls[2].resolve({items:[{id:'item'}]});await current;
assert.equal(state.inventorySaving,false);assert.equal(statuses[0][0],'ОСТАТОК ПОПОЛНЕН.');
""",
        )

    def test_inventory_search_invalidates_old_read_before_debounce_and_viewer_change(self) -> None:
        self.run_node(
            self.inventory_functions(
                "loadInventoryItems",
                "handleInventorySearchInput",
                "handleMobileInventorySearchInput",
            ),
            """
const timers=[];const window={setTimeout(fn){timers.push(fn);return timers.length;},clearTimeout(){}};
els.inventorySearchInput={value:'new'};els.mobileInventorySearchInput={value:'mobile'};
const old=loadInventoryItems();handleInventorySearchInput();calls[0].resolve({items:[{id:'old'}]});await old;
assert.deepEqual(state.inventoryItems,[]);
handleMobileInventorySearchInput();timers[0]();assert.equal(calls.length,1);
state.viewerStateGeneration++;timers[1]();assert.equal(calls.length,1);
""",
        )

    def test_inventory_new_card_write_keeps_captured_client_and_material_intent(self) -> None:
        self.run_node(
            self.inventory_functions("writeOffInventoryItem")
            + functions(
                "app_main_before_printing.js",
                "persistCardPayload",
                "ensureRepairOrderCard",
                "requireRepairOrderCardId",
            ),
            """
state.editingId=null;state.pendingCardClientId='client-A';state.pendingCardClientVersion='v1';state.actor='actor-A';
function currentCardPayload(){return {title:'draft'};}
function applyCardModalState(card){state.activeCard=card;state.editingId=card.id;}
async function refreshSnapshot(){} async function refreshRepairOrdersListAfterMutation(){}
async function loadInventoryItems(){return {items:[]};}function repairOrderCardRequiredMessage(){return 'missing';}
function mobileCardHasRequiredFields(card){return Boolean(card?.id && card.updated_at);}
state.fullCardCache=new Map();
function snapshotCardById(){return null;}
const created={id:'created-A',title:'draft',client_id:'client-A',client_vehicle_id:'',created_at:'2027-01-01T00:00:01Z',updated_at:'2027-01-01T00:00:01Z'};
let wrong=true;
api=async function(path,options){
  calls.push({path,options});
  if(path==='/api/write_off_inventory_item')return inventoryMaterialResponse('created-A');
  if(options?.body?.receipt_only)return {card:created,replayed:true};
  return {card:wrong?{...created,id:'other-A'}:created};
};
await writeOffInventoryItem();
assert.deepEqual(calls.map(call=>call.path),['/api/create_card','/api/create_card']);
assert.deepEqual(calls[1].options.body,{...calls[0].options.body,receipt_only:true});
assert.equal(state.editingId,null);assert.equal(state.inventoryMaterialSaving,false);
// Simulate a separate editor after the failed attempt.
wrong=false;calls.length=0;state.cardPersistCheckpoint=null;
await writeOffInventoryItem();
assert.deepEqual(calls.map(call=>call.path),['/api/create_card','/api/create_card','/api/write_off_inventory_item']);
assert.deepEqual(calls[1].options.body,{...calls[0].options.body,receipt_only:true});
assert.equal(calls[0].options.body.client_id,'client-A');assert.equal(calls[0].options.body.expected_client_updated_at,'v1');
assert.equal(calls[2].options.body.card_id,'created-A');
assert.equal(calls[2].options.body.actor_name,'actor-A');assert.equal(state.inventoryMaterialSaving,false);
assert.equal(statuses.at(-1)[0],'МАТЕРИАЛ СПИСАН СО СКЛАДА.');
""",
        )

    def test_inventory_duplicate_write_and_closed_draft_do_not_continue(self) -> None:
        self.run_node(
            self.inventory_functions("writeOffInventoryItem"),
            """
const pending=deferred();let prepares=0;
function requireRepairOrderCardId(){prepares++;return pending.promise;}
const old=writeOffInventoryItem();await writeOffInventoryItem();assert.equal(prepares,1);
state.cardEditingGeneration=1;pending.resolve('card-A');await old;
assert.deepEqual(calls,[]);assert.deepEqual(statuses,[]);assert.equal(state.inventoryMaterialSaving,false);
""",
        )

    def test_inventory_write_checks_context_after_nested_refresh(self) -> None:
        self.run_node(
            self.inventory_functions("writeOffInventoryItem"),
            """
const refreshed=deferred();let entered=false,loads=0;
async function requireRepairOrderCardId() {return 'card-A';}
function refreshRepairOrdersListAfterMutation() {entered=true;return refreshed.promise;}
async function loadInventoryItems() {loads++;}
const old=writeOffInventoryItem();await Promise.resolve();
calls[0].resolve(inventoryMaterialResponse());while(!entered)await Promise.resolve();
state.viewerStateGeneration++;state.operatorSessionToken='B';state.editingId='card-B';
refreshed.resolve();await old;assert.equal(loads,0);assert.deepEqual(statuses,[]);
""",
        )

    def test_inventory_old_write_error_and_finally_leave_new_write_pending(self) -> None:
        self.run_node(
            self.inventory_functions("writeOffInventoryItem", "returnInventoryMovement"),
            """
async function requireRepairOrderCardId(){return state.editingId;}
async function loadInventoryItems(){return {items:[]};}async function refreshRepairOrdersListAfterMutation(){}
const old=writeOffInventoryItem();await Promise.resolve();
state.viewerStateGeneration++;state.inventoryMaterialSaving=false;
const current=returnInventoryMovement();await Promise.resolve();
calls[0].reject(new Error('old failure'));await old;
assert.equal(state.inventoryMaterialSaving,true);assert.deepEqual(statuses,[]);
calls[1].resolve(inventoryMaterialResponse('card-A','return'));await current;assert.equal(state.inventoryMaterialSaving,false);
assert.equal(statuses.at(-1)[0],'СПИСАНИЕ ВОЗВРАЩЕНО НА СКЛАД.');
""",
        )

    def test_cash_journal_old_error_success_and_download_have_no_new_viewer_effect(self) -> None:
        self.run_node(
            functions(
                "cash_journal.js",
                "cashJournalAsyncContext",
                "openCashJournalModal",
                "downloadCashJournal",
            ),
            """
const tasks=[];function loadCashJournalData(){const t=deferred();tasks.push(t);return t.promise;}
const CASH_JOURNAL_RENDER_BATCH_SIZE=100;els.cashboxJournalText={innerHTML:''};
function cashJournalDefaultFilters(){return {};}
function syncCashJournalModeButtons() {} function renderCashJournalLoading(){return 'loading';}
function renderCashJournal(data){return data.text;}function escapeHtml(s){return s;}
let downloads=0;function triggerBlobDownload(){downloads++;}
const old=openCashJournalModal(),current=openCashJournalModal();
tasks[1].resolve({text:'current'});await current;tasks[0].resolve({text:'old'});await old;
assert.equal(els.cashboxJournalText.innerHTML,'current');
const stale=openCashJournalModal();state.viewerStateGeneration++;state.operatorSessionToken='B';
const next=openCashJournalModal();tasks[3].resolve({text:'B'});await next;
tasks[2].reject(new Error(''));await stale;assert.equal(els.cashboxJournalText.innerHTML,'B');
const download=downloadCashJournal();state.viewerStateGeneration++;
tasks[4].reject(new Error(''));await download;assert.deepEqual(statuses,[]);assert.equal(downloads,0);
const staleDownload=downloadCashJournal();state.employeesCashboxesAccessRevision=1;
tasks[5].resolve({text:'old'});await staleDownload;assert.equal(downloads,0);
""",
        )

    def test_viewer_reset_clears_inventory_caches_inputs_timers_and_pending_controls(self) -> None:
        self.run_node(
            functions(
                "app_main_before_printing.js",
                "clearEmployeesCashboxesModuleState",
                "resetClientMutationControls",
                "clearClientSuggestionResults",
                "cancelObsoleteClientSuggestionRequests",
                "hideClientSuggestions",
                "resetViewerScopedState",
            ),
            """
const cleared=[];const window={clearTimeout(id){cleared.push(id);}};
function clearCardOpenSideEffectTimer(){}
function clearBoardSearchState(){}function clearDisplayDashboardImageDrafts(){}
function resetCardModalState(){}
function resetOperatorAdminViewerState(){}
const CARD_JOURNAL_INITIAL_LIMIT=50;
for(const key of ['clientProfileUncertainEffects','fullCardCache','cardFetchInFlight','cardSeenSuppressions','unreadHoverTimers','unreadSeenDeferredTimers','unreadSeenInFlight'])state[key]=new Map();
state.inventorySearchTimer=10;state.mobileInventorySearchTimer=11;
const suggestionController = new AbortController();
const removedSuggestionClasses = [];
state.clientSuggestTimer = 12;
state.clientSuggestionGeneration = 2;
state.clientSuggestionSignature = 'old signature';
state.clientSuggestionRequests = new Map([['old query', {controller:suggestionController}]]);
state.clientSuggestionProfiles = {old:{id:'old'}};
state.clientSuggestions = [{id:'old'}];
state.clientSuggestionFocusIndex = 0;
state.clientSuggestionQuery = 'old query';
els.clientMatchPanel = {classList:{remove(name){removedSuggestionClasses.push(name);}}};
els.clientMatchList = {innerHTML:'old suggestions'};
state.inventoryItems=[{id:'old'}];state.inventoryMovements=[{id:'old'}];
state.inventoryRequests={save:{}};state.inventorySaving=true;state.inventoryMaterialSaving=true;
state.inventoryMovementsLoading=true;state.cashboxJournalData={text:'old'};
els.inventorySearchInput={value:'private search'};els.mobileInventoryNameInput={value:'private name'};
els.cashboxJournalText={textContent:'private journal'};
els.employeeSalaryActionConfirmButton={disabled:true};els.employeeSalaryAdvanceConfirmButton={disabled:true};
els.employeeShiftAccrualConfirmButton={disabled:true};
resetViewerScopedState();
assert.deepEqual(cleared,[10,11,12]);
assert.equal(state.viewerStateGeneration,1);
assert.equal(state.clientSuggestTimer,null);
assert.equal(state.clientSuggestionGeneration,3);
assert.equal(state.clientSuggestionSignature,null);
assert.equal(state.clientSuggestionRequests.size,0);
assert.equal(suggestionController.signal.aborted,true);
assert.deepEqual(state.clientSuggestionProfiles,{});
assert.deepEqual(state.clientSuggestions,[]);
assert.equal(state.clientSuggestionFocusIndex,-1);
assert.equal(state.clientSuggestionQuery,'');
assert.deepEqual(removedSuggestionClasses,['is-visible']);
assert.equal(els.clientMatchList.innerHTML,'');
assert.equal(state.inventoryRequests,null);
assert.deepEqual(state.inventoryItems,[]);assert.deepEqual(state.inventoryMovements,[]);
assert.equal(state.inventorySaving,false);assert.equal(state.inventoryMaterialSaving,false);
assert.equal(state.inventoryMovementsLoading,false);assert.equal(state.cashboxJournalData,null);
assert.equal(els.inventorySearchInput.value,'');assert.equal(els.mobileInventoryNameInput.value,'');
assert.equal(els.cashboxJournalText.textContent,'');assert.equal(els.employeeSalaryActionConfirmButton.disabled,false);
assert.equal(els.employeeSalaryAdvanceConfirmButton.disabled,false);assert.equal(els.employeeShiftAccrualConfirmButton.disabled,false);
""",
        )

    def test_card_save_stale_success_error_and_finally_do_not_touch_new_save(self) -> None:
        self.run_node(
            functions(
                "app_main_before_printing.js", "captureCardEditingContext", "adoptPersistedCard"
            )
            + functions("app_main_after_printing.js", "saveCard"),
            """
const tasks=[];
async function persistCardPayload(payload){
 const current=captureCardSaveWorkspace(),task=deferred();tasks.push(task);
 const data=await task.promise;
 if(current() && data)adoptPersistedCard(data,payload);
 return data;
}
state.activeCardIsFull=true;els.saveCardButton={disabled:false};
els.cardModal={classList:{contains(){return true;}}};
let patches=0,closes=0,clean=0;
function currentCardPayload(){return {title:'card'};}
function clearCardOpenSideEffectTimer(){}function cancelDeferredCardSeen(){return false;}
function syncCardFilesMutationState(){els.saveCardButton.disabled=Boolean(state.cardSaveInFlight||state.cardFilesMutationRequest);}
function syncCardSaveDirtyState(){}function perfMeasureAsync(_name,callback){return callback();}
function applySavedCardLocalPatch(){patches++;}function rememberCardModalCleanState(){clean++;}
function closeCardModal(){closes++;}function deferCardSeen(){throw new Error('stale seen');}
for(const reject of [false,true]){
 state.cardSaveInFlight=false;const old=saveCard();
 state.viewerStateGeneration++;state.cardSaveInFlight=false;const current=saveCard();
 const index=tasks.length-2;
 if(reject)tasks[index].reject(new Error('old failure'));else tasks[index].resolve({card:{id:'old'}});
 assert.equal(await old,false,'stale save result');assert.equal(state.cardSaveInFlight,true,'current save remains active');assert.equal(els.saveCardButton.disabled,true,'current save keeps button disabled');
 assert.equal(patches,0);assert.equal(closes,0);assert.equal(clean,0);assert.deepEqual(statuses,[]);
 tasks[index+1].resolve(null);assert.equal(await current,false,'empty current result');
 assert.equal(state.cardSaveInFlight,false,'current save releases state');assert.equal(els.saveCardButton.disabled,false,'current save releases button');
}
const valid=saveCard();tasks.at(-1).resolve({card:{id:'card-A'},meta:{changed:true}});
assert.equal(await valid,true,'valid save result');assert.equal(patches,1);assert.equal(clean,1);assert.equal(closes,1);
""",
        )

    def test_card_creation_does_not_link_apply_or_refresh_into_new_viewer(self) -> None:
        self.run_node(
            functions(
                "app_main_before_printing.js",
                "captureCardEditingContext",
                "persistCardPayload",
                "ensureRepairOrderCard",
            ),
            """
state.editingId=null;state.activeCard=null;state.pendingCardClientId='client-A';state.pendingCardClientVersion='v1';
let applied=0,refreshed=0;function currentCardPayload(){return {title:'draft-A'};}
function applyCardModalState(){applied++;}async function refreshSnapshot(){refreshed++;}
function repairOrderCardRequiredMessage(){return 'missing';}
const first=deferred();api=async function(path,options){calls.push({path,options});return calls.length===1?first.promise:{card:{id:'created-A'}};};
const old=ensureRepairOrderCard();state.viewerStateGeneration++;state.operatorSessionToken='B';state.editingId='card-B';state.pendingCardClientId='client-B';
first.resolve({card:{id:'created-A'}});await old;
assert.equal(calls.length,1);assert.equal(applied,0);assert.equal(refreshed,0);assert.deepEqual(statuses,[]);
""",
        )

    def test_new_draft_after_close_cannot_receive_old_draft_result_in_same_session(self) -> None:
        self.run_node(
            functions(
                "app_main_before_printing.js",
                "captureCardEditingContext",
                "persistCardPayload",
                "ensureRepairOrderCard",
            ),
            """
state.editingId=null;state.pendingCardClientId='client-A';state.pendingCardClientVersion='v1';
function currentCardPayload(){return {title:'draft'};}
function applyCardModalState(){throw new Error('old draft applied');}
async function refreshSnapshot(){throw new Error('old refresh');}
const old=ensureRepairOrderCard();state.cardEditingGeneration=1;
calls[0].resolve({card:{id:'old-draft'}});assert.equal(await old,null);
assert.equal(calls.length,1);assert.deepEqual(statuses,[]);
""",
        )


if __name__ == "__main__":
    unittest.main()

"""DOM reuse on timer ticks and synchronous order totals on disposable CRM state."""

from tests.browser_ui_support import UiBrowserTestCase


class BoardAndOrderRenderingBrowserTests(UiBrowserTestCase):
    def test_timer_tick_preserves_the_card_and_its_virtual_copy(self):
        self.load_board()
        result = self.page.evaluate("""() => {
          const preferences = defaultPersonalBoardPreferences();
          preferences.extra_column.is_open = true;
          applyPersonalBoardPreferences(preferences);
          const {tag_label: label, tag_color: color} = preferences.extra_column.filter;
          const column = state.snapshot.columns.find(c => c.id !== PARTS_STORE_COLUMN_ID).id;
          const now = Date.now;
          const start = now();
          const card = {id:'a', column, title:'First', tag_items:[{label, color}],
            timer_state:'running', deadline_total_seconds:100,
            deadline_timestamp:new Date(start + 16000).toISOString()};
          state.snapshot.cards = [card, {...card, id:'b', title:'Second', tag_items:[]}];
          try {
            Date.now = () => start;
            refreshBoardTimerVisuals();
            renderBoard();
            const copies = boardCardElementsById('a');
            const other = boardCardElementsById('b')[0];
            const primary = copies.find(el => !el.dataset.virtualCard);
            primary.tabIndex = 0;
            primary.focus();
            const list = primary.parentElement;
            list.style.cssText = 'max-height:60px;overflow:auto';
            list.scrollTop = 8;
            handleBoardCardDragStart({target:primary});
            Date.now = () => start + 1100;
            refreshBoardTimerVisuals();
            renderBoard();
            const stable = copies.map(el => {
              const lamp = el.querySelector('.lamp');
              return [el.isConnected, el.dataset.status, lamp.title, lamp.getAttribute('aria-label')];
            });
            const interaction = [document.activeElement === primary, list.scrollTop > 0,
              primary.classList.contains('is-dragging')];
            finishCardDrag();
            card.title = 'Updated';
            renderBoard();
            const changed = boardCardElementsById('a').map(el => el.querySelector('.card__title').textContent);
            card.deadline_timestamp = new Date(start + 61100).toISOString();
            renderBoard();
            const titles = boardCardElementsById('a').map(el => el.querySelector('.lamp').title);
            card.timer_state = 'inactive';
            renderBoard();
            const stopped = boardCardElementsById('a').map(el => el.dataset.indicator);
            return {stable, interaction, changed, titles, stopped, other:other.isConnected};
          } finally { Date.now = now; }
        }""")
        self.assertEqual(
            result["stable"], [[True, "critical", "Таймер: 00:00:14", "Таймер: 00:00:14"]] * 2
        )
        self.assertEqual(result["interaction"], [True, True, True])
        self.assertEqual(result["changed"], ["Updated"] * 2)
        self.assertEqual(result["titles"], ["Таймер: 00:01:00"] * 2)
        self.assertEqual(result["stopped"], ["inactive"] * 2)
        self.assertTrue(result["other"])

    def test_one_row_pass_per_input_and_one_dirty_check_per_frame(self):
        card = self.create_card("SYNTHETIC ORDER")
        self.load_board()
        self.open_card(card)
        self.page.click("#repairOrderButton")
        self.page.wait_for_function("state.repairOrderWriteReady && !state.repairOrderLoading")
        result = self.page.evaluate("""async () => {
          state.repairOrderPayments = [{id:'payment', amount:'25', payment_method:'cash'}];
          renderRepairOrderRows('works', Array.from({length:10}, () => ({quantity:'1', price:'1'})));
          renderRepairOrderRows('materials', [{total:'15'}, {quantity:'0', price:'20'}]);
          rememberRepairOrderModalCleanState();
          const price = repairOrderRowsBody('works').querySelector('[data-repair-order-cell="price"]');
          const read = readRepairOrderRowElement, check = repairOrderModalHasUnsavedChanges;
          let reads, checks;
          readRepairOrderRowElement = row => { reads++; return read(row); };
          repairOrderModalHasUnsavedChanges = (...args) => { checks++; return check(...args); };
          async function frame(values) {
            reads = checks = 0;
            for (const value of values) {
              price.value = value;
              price.dispatchEvent(new Event('input', {bubbles:true}));
            }
            const due = state.repairOrderSummary.cash_due;
            const blocked = els.repairOrderCloseButton.disabled;
            await new Promise(requestAnimationFrame);
            return {reads, checks, due, blocked, dirty:els.repairOrderSaveButton.classList.contains('is-dirty')};
          }
          try {
            return [await frame(['2']), await frame(['3', '4', '1'])];
          } finally {
            readRepairOrderRowElement = read;
            repairOrderModalHasUnsavedChanges = check;
          }
        }""")
        self.assertEqual(
            result,
            [
                {"reads": 12, "checks": 1, "due": 1, "blocked": True, "dirty": True},
                {"reads": 36, "checks": 1, "due": 0, "blocked": False, "dirty": False},
            ],
        )

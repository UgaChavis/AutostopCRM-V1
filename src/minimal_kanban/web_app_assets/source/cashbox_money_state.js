    const cashboxMoneyCheckpoints = new Map();
    const cashboxAmountHint = 'Введите сумму цифрами, например 1 234,56.';

    function parseCashboxAmount(value) {
      // Preview and POST must agree. Never turn "1e3" into "13" by dropping letters.
      const text = String(value ?? '').trim().replace(/[\u00a0\u202f]/g, ' ');
      if (!/^(?:(?:\d+|\d{1,3}(?: \d{3})+)(?:[.,]\d{0,2})?|[.,]\d{1,2})$/.test(text)) return null;
      const [rubles, fraction = ''] = text.replace(/ /g, '').split(/[.,]/);
      const kopecks = fraction.padEnd(2, '0');
      const minor = Number(rubles + kopecks);
      if (!Number.isSafeInteger(minor) || minor <= 0) return null;
      const amount = String(Number(rubles)) + (kopecks === '00' ? '' : '.' + kopecks);
      return { amount, minor };
    }

    function readCashboxAmount(field) {
      const parsed = parseCashboxAmount(field?.value);
      if (parsed) return parsed.amount;
      field?.focus({ preventScroll: true });
      setStatus(cashboxAmountHint, true);
      return null;
    }

    function cashboxMoneyWriteBody(path, body) {
      const cashbox = state.activeCashbox?.cashbox;
      if (path === '/api/create_cashbox_transfer') {
        const source = (state.cashboxes || []).find((item) => item.id === body.from_cashbox_id);
        const target = (state.cashboxes || []).find((item) => item.id === body.to_cashbox_id);
        return { ...body, expected_from_updated_at: source?.updated_at, expected_to_updated_at: target?.updated_at };
      }
      if (path === '/api/cancel_cash_transaction') {
        return { ...body, expected_cashbox_updated_at: cashbox?.updated_at };
      }
      return { ...body, expected_updated_at: cashbox?.updated_at };
    }

    function cashboxMoneyRetryIsGuarded(checkpoint) {
      const body = checkpoint.body;
      const revisions = body.from_cashbox_id
        ? [[body.from_cashbox_id, body.expected_from_updated_at], [body.to_cashbox_id, body.expected_to_updated_at]]
        : [[body.cashbox_id, body.expected_updated_at || body.expected_cashbox_updated_at]];
      if (body.expected_related_cashbox_updated_at) {
        revisions.push([checkpoint.cashboxIds[1], body.expected_related_cashbox_updated_at]);
      }
      return revisions.every(([id, expected]) => expected
        && (state.cashboxes || []).find((cashbox) => cashbox.id === id)?.updated_at === expected);
    }

    function applyCommittedCashboxView(data, body, sourceId) {
      const view = data?.cashbox_view;
      if (!cashboxViewHasPage(view, sourceId)) return false;
      const movement = data.source_transaction || data.transaction;
      const row = view.detail.transactions.find(item => item.id === movement?.id);
      if (!row || movement.cashbox_id !== sourceId || row.amount_minor !== movement.amount_minor
        || row.direction !== movement.direction
        || !currentCashboxSummary(data.from_cashbox || data.cashbox, view.detail.cashbox)) return false;
      if (body.to_cashbox_id) {
        const target = data.target_transaction;
        const summary = view.cashboxes.find(box => box.id === body.to_cashbox_id);
        if (!currentCashboxSummary(data.to_cashbox, summary) || target?.cashbox_id !== summary.id
          || movement.related_transaction_id !== target.id || target.related_transaction_id !== movement.id
          || !movement.transfer_group_id || movement.transfer_group_id !== target.transfer_group_id
          || movement.direction !== 'expense' || target.direction !== 'income'
          || movement.amount_minor !== target.amount_minor) return false;
      }
      state.cashboxes = view.cashboxes;
      state.cashboxesLoaded = true;
      state.cashboxesReferencesOnly = false;
      showCashboxPage(view.detail, sourceId);
      return true;
    }

    async function runCashboxMoneyMutation(path, body, { receipt, verifyRead, onSuccess, onError, relatedCashboxId } = {}) {
      if (state.cashboxMoneyRequest) return false;
      const accessCurrent = cashboxNotificationViewerGuard();
      const viewer = state.viewerStateGeneration;
      const session = state.operatorSessionToken;
      const mobile = Boolean(state.mobileLite);
      const parent = (state.modalStack || []).find((entry) => entry?.key === 'cashboxes');
      const original = state.activeCashbox;
      const cashboxId = String(body.cashbox_id || body.from_cashbox_id || '');
      if (!cashboxId || cashboxId !== original?.cashbox?.id || !operatorCanAccessEmployeesCashboxes()) return false;
      const cashboxIds = [cashboxId, body.to_cashbox_id || relatedCashboxId].filter(Boolean);
      const key = JSON.stringify([viewer, session, path, body]);
      const ownsViewer = () => accessCurrent() && operatorCanAccessEmployeesCashboxes();
      const ownsUi = () => ownsViewer()
        && (mobile ? state.mobileView === 'cashboxes' : !parent || (state.modalStack || []).includes(parent))
        && String(state.activeCashbox?.cashbox?.id || state.activeCashboxId || '') === cashboxId;
      const request = beginCashboxMoneyRequest();
      if (!request) return false;
      let checkpoint = cashboxMoneyCheckpoints.get(key);
      const unresolved = [...cashboxMoneyCheckpoints.values()].find((item) => item.owner === session
        && item.cashboxIds.some((id) => cashboxIds.includes(id)) && item.uncertain
        && !(item === checkpoint && item.retrySafe));
      if (!checkpoint) {
        checkpoint = { owner: session, cashboxIds, body: cashboxMoneyWriteBody(path, body), confirmed: null, uncertain: false };
      }
      const reload = async () => {
        const data = await refreshCashboxesAfterMoneyMutation({ openModal: false, deferDetail: false });
        if (!data && ownsViewer() && state.cashboxMoneyRequest === request && !state.activeCashbox) {
          state.activeCashbox = original;
          state.activeCashboxId = cashboxId;
        }
        return data;
      };
      let completed = false;
      let rendered = false;
      try {
        if (unresolved) {
          throw new Error('РЕЗУЛЬТАТ ПРЕДЫДУЩЕЙ ОПЕРАЦИИ НЕ ПОДТВЕРЖДЁН. ПОВТОР ОСТАНОВЛЕН; СВЕРЬТЕ ДВИЖЕНИЯ ПО КАССЕ.');
        }
        if (!checkpoint.confirmed) {
          cashboxMoneyCheckpoints.set(key, checkpoint);
          const previouslyUncertain = checkpoint.uncertain;
          checkpoint.retrySafe = false;
          const controller = new AbortController();
          const timeout = globalThis.setTimeout(() => controller.abort(), 90000);
          try {
            const useView = !mobile && (path === '/api/create_cash_transaction' || path === '/api/create_cashbox_transfer');
            const write = useView ? { ...checkpoint.body, include_cashbox_view: true } : checkpoint.body;
            const data = await api(path, { method: 'POST', body: write, signal: controller.signal });
            if (!ownsViewer() || state.cashboxMoneyRequest !== request) return false;
            if (!receipt?.(data)) throw new Error('СЕРВЕР НЕ ПОДТВЕРДИЛ РЕЗУЛЬТАТ ОПЕРАЦИИ.');
            checkpoint.confirmed = data;
            checkpoint.uncertain = false;
            abortCashboxesLoad();
          } catch (error) {
            if (previouslyUncertain || !(error?.status >= 400 && error.status < 500 && error.code !== 'invalid_json')) checkpoint.uncertain = true;
            else cashboxMoneyCheckpoints.delete(key);
            throw error;
          } finally {
            globalThis.clearTimeout(timeout);
          }
          // Only this request's freshly confirmed response is eligible.
          // A retry after an interrupted read must obtain a new revision.
          if (ownsUi() && !mobile && original === state.activeCashbox) {
            rendered = applyCommittedCashboxView(checkpoint.confirmed, body, cashboxId);
          }
        }
        if (!ownsUi()) return false;
        if (!rendered && !await reload()) throw new Error('ОПЕРАЦИЯ ЗАПИСАНА, НО ЭКРАН НЕ ОБНОВИЛСЯ. ПОВТОРИТЕ ОБНОВЛЕНИЕ.');
        if (!ownsUi()) return false;
        cashboxMoneyCheckpoints.delete(key);
        completed = true;
      } catch (error) {
        if (!ownsViewer() || state.cashboxMoneyRequest !== request) return false;
        if (checkpoint.uncertain || unresolved || error?.status === 409) {
          try {
            if (await reload() && checkpoint.uncertain && ownsUi()) {
              const verified = await verifyRead?.(state.activeCashbox);
              if (!ownsUi() || state.cashboxMoneyRequest !== request) return false;
              if (verified) {
                cashboxMoneyCheckpoints.delete(key);
                completed = true;
              } else {
                checkpoint.retrySafe = cashboxMoneyRetryIsGuarded(checkpoint);
              }
            }
          } catch (_) {}
        }
        if (!completed && ownsViewer() && state.cashboxMoneyRequest === request) {
          const uncertain = (checkpoint.uncertain || Boolean(unresolved)) && !checkpoint.retrySafe;
          const message = String(error?.message || 'НЕ УДАЛОСЬ ВЫПОЛНИТЬ ОПЕРАЦИЮ.')
            + (uncertain ? ' НЕ ПОВТОРЯЙТЕ ЗАПИСЬ ДО ПОДТВЕРЖДЕНИЯ РЕЗУЛЬТАТА.' : checkpoint.retrySafe ? ' СПИСОК ОБНОВЛЕН. МОЖНО ПОВТОРИТЬ ПОПЫТКУ.' : '');
          setStatus(message, true);
          if (ownsUi()) onError?.(message);
        }
      } finally {
        request.release();
      }
      if (completed && ownsUi()) onSuccess?.(checkpoint.confirmed);
      return completed;
    }

    async function submitMobileCashboxAction() {
      if (!requireEmployeesCashboxesAccess()) return;
      const action = String(state.mobileCashboxAction || '');
      const cashbox = state.activeCashbox?.cashbox
        || (Array.isArray(state.cashboxes) ? state.cashboxes.find((item) => item.id === state.activeCashboxId) : null)
        || null;
      if (!cashbox?.id) return setStatus('СНАЧАЛА ВЫБЕРИТЕ КАССУ.', true);
      const amount = readCashboxAmount(els.mobileCashboxAmountInput);
      if (!amount) return;
      const note = String(els.mobileCashboxNoteInput?.value || '').trim();
      if (action === 'expense' && !cashboxExpenseNoteIsValid(note)) {
        els.mobileCashboxNoteInput?.focus({ preventScroll: true });
        return setStatus('ДЛЯ СПИСАНИЯ УКАЖИТЕ КОММЕНТАРИЙ НЕ КОРОЧЕ 10 СИМВОЛОВ.', true);
      }
      let path = '/api/create_cash_transaction';
      let body = { cashbox_id: cashbox.id, direction: action === 'expense' ? 'expense' : 'income', amount, note, actor_name: state.actor, source: 'ui' };
      if (action === 'transfer') {
        const targetId = String(els.mobileCashboxTargetSelect?.value || '').trim();
        if (!targetId || targetId === cashbox.id) return setStatus('УКАЖИТЕ КАССУ ДЛЯ ПЕРЕМЕЩЕНИЯ.', true);
        path = '/api/create_cashbox_transfer';
        body = { from_cashbox_id: cashbox.id, to_cashbox_id: targetId, amount, note, actor_name: state.actor, source: 'ui' };
      }
      return runCashboxMoneyMutation(path, body, {
        receipt: (data) => action === 'transfer' ? data?.source_transaction?.id && data?.target_transaction?.id : data?.transaction?.id,
        onSuccess: () => {
          if (els.mobileCashboxAmountInput) els.mobileCashboxAmountInput.value = '';
          if (els.mobileCashboxNoteInput) els.mobileCashboxNoteInput.value = '';
          state.mobileCashboxAction = '';
          renderMobileCashboxes();
          setStatus(action === 'transfer' ? 'ПЕРЕМЕЩЕНИЕ СОХРАНЕНО.' : action === 'expense' ? 'СПИСАНИЕ СОХРАНЕНО.' : 'ПОСТУПЛЕНИЕ СОХРАНЕНО.', false);
        },
      });
    }

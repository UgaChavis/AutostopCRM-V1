    // @include card_save_controls.js

    const cardFileUploadEffects = new Map();

    function beginCardFileUpload(cardId, previous = null) {
      const key = 'autostop:card-file-upload:' + JSON.stringify(cardId);
      const blocked = 'РЕЗУЛЬТАТ ЗАГРУЗКИ НЕ ПОДТВЕРЖДЁН. ПРОВЕРЬТЕ ФАЙЛЫ; ПОВТОР ОСТАНОВЛЕН.';
      let stored;
      try { stored = window.sessionStorage.getItem(key); }
      catch (_) { throw new Error('НЕВОЗМОЖНО ПРОВЕРИТЬ ЗАЩИТУ ЗАГРУЗКИ. ПОВТОР ОСТАНОВЛЕН.'); }
      const current = cardFileUploadEffects.get(key);
      if (current && current === previous && stored === '1') return current;
      if (current || stored !== null) throw new Error(blocked);
      const effect = { key };
      cardFileUploadEffects.set(key, effect);
      try {
        window.sessionStorage.setItem(key, '1');
        if (window.sessionStorage.getItem(key) !== '1') throw new Error('storage');
      } catch (_) {
        cardFileUploadEffects.delete(key); // No POST started; any stored marker remains blocking.
        throw new Error('НЕВОЗМОЖНО СОХРАНИТЬ ЗАЩИТУ ЗАГРУЗКИ. ПОВТОР ОСТАНОВЛЕН.');
      }
      return effect;
    }

    function finishCardFileUpload(effect) {
      if (!effect || cardFileUploadEffects.get(effect.key) !== effect) return false;
      try {
        window.sessionStorage.removeItem(effect.key);
        if (window.sessionStorage.getItem(effect.key) !== null) return false;
      } catch (_) {
        try { window.sessionStorage.setItem(effect.key, '1'); } catch (_) { /* Retain the in-memory block. */ }
        return false;
      }
      cardFileUploadEffects.delete(effect.key);
      return true;
    }

    function cardFileUploadInitialIds(card, cardId) {
      if (!mobileCardHasRequiredFields(card) || card.id !== cardId) throw new Error('СПИСОК ФАЙЛОВ НЕ ПОДТВЕРЖДЕН.');
      const ids = new Set();
      for (const item of card.attachments) {
        if (typeof item.id !== 'string' || !item.id || item.id !== item.id.trim() || typeof item.removed !== 'boolean' || ids.has(item.id)) throw new Error('СПИСОК ФАЙЛОВ НЕ ПОДТВЕРЖДЕН.');
        ids.add(item.id);
      }
      return ids;
    }

    function cardFileUploadReceipt(data, cardId, initialIds, receipts) {
      const id = data?.attachment?.id;
      return typeof id === 'string' && id && id === id.trim() && data.attachment.removed === false
        && !initialIds.has(id) && !receipts.includes(id)
        && mobileCardHasRequiredFields(data.card) && data.card.id === cardId && data.card.attachments.filter((item) => item.id === id).length === 1
        && findCardAttachment(data.card, id)?.removed === false ? id : '';
    }

    function cardFileUploadErrorIsDefinite(error) {
      return error?.status >= 400 && error.status < 500 && ![408, 429].includes(error.status)
        && ['validation_error', 'not_found', 'archived_card', 'state_write_conflict'].includes(error.code);
    }

    function cardFileUploadIsActive(effect) {
      return Boolean(effect && cardFileUploadEffects.get(effect.key) === effect);
    }

    function cardPersistPayloadKey(payload) {
      const { expected_updated_at, deadline, ...content } = payload;
      return JSON.stringify(content);
    }

    function cardPersistPayloadMatches(card, payload) {
      if (!card) return false;
      return ['title', 'vehicle', 'description', 'column'].every((key) => String(card[key] || '') === String(payload[key] || ''))
        && JSON.stringify(normalizeDraftTags(card.tag_items || card.tags || [])) === JSON.stringify(normalizeDraftTags(payload.tags || []))
        && Object.entries(payload.vehicle_profile || {}).every(([key, value]) =>
          JSON.stringify(card.vehicle_profile?.[key]) === JSON.stringify(value));
    }

    function cardPersistErrorIsDefinite(error) {
      return error?.status >= 400 && error.status < 500 && ![408, 429].includes(error.status) && error.code !== 'invalid_json';
    }

    async function cardPersistWrite(path, body) {
      const controller = new AbortController();
      const timeoutId = window.setTimeout(() => controller.abort(), 45000);
      try {
        return await api(path, { method: 'POST', body, signal: controller.signal });
      } finally {
        window.clearTimeout(timeoutId);
      }
    }

    const cardLinkEffects = new Set();

    function requireCardLinkSettled(cardId, isCurrent = null) {
      if (isCurrent && !isCurrent()) return '';
      const key = 'autostop:card-link:' + JSON.stringify(cardId);
      try {
        if (cardLinkEffects.has(key) || window.sessionStorage.getItem(key) !== null) {
          throw Object.assign(new Error('РЕЗУЛЬТАТ ПРИВЯЗКИ НЕ ПОДТВЕРЖДЁН. ПРОВЕРЬТЕ КАРТОЧКУ; ПОВТОР ОСТАНОВЛЕН, ЧЕРНОВИК СОХРАНЁН.'), { linkUncertain: true });
        }
      } catch (error) {
        if (!error?.linkUncertain) error = Object.assign(new Error('НЕВОЗМОЖНО ПРОВЕРИТЬ СОСТОЯНИЕ ПРИВЯЗКИ. ЗАПИСЬ ОСТАНОВЛЕНА, ЧЕРНОВИК СОХРАНЁН.'), { localValidation: true });
        if (isCurrent) { if (isCurrent()) setStatus(error.message, true); return ''; }
        throw error;
      }
      return key;
    }

    async function cardLinkWrite(body, beforeVehicleId, isCurrent) {
      if (!isCurrent()) return null;
      const key = requireCardLinkSettled(body.card_id);
      const blocked = () => Object.assign(new Error('РЕЗУЛЬТАТ ПРИВЯЗКИ НЕ ПОДТВЕРЖДЁН. ПРОВЕРЬТЕ КАРТОЧКУ; ПОВТОР ОСТАНОВЛЕН, ЧЕРНОВИК СОХРАНЁН.'), { linkUncertain: true });
      try {
        cardLinkEffects.add(key);
        window.sessionStorage.setItem(key, '1');
        if (window.sessionStorage.getItem(key) !== '1') throw new Error('storage');
      } catch (error) {
        if (error?.linkUncertain) throw error;
        cardLinkEffects.delete(key); // No POST has started; a partially written storage marker stays intact.
        throw Object.assign(new Error('НЕВОЗМОЖНО СОХРАНИТЬ ЗАЩИТУ ПРИВЯЗКИ. ЗАПИСЬ ОСТАНОВЛЕНА.'), { localValidation: true });
      }
      const release = () => {
        try {
          window.sessionStorage.removeItem(key);
          if (window.sessionStorage.getItem(key) !== null) return false;
          cardLinkEffects.delete(key);
          return true;
        } catch (_) {
          try { window.sessionStorage.setItem(key, '1'); } catch (_) { /* Keep the in-memory block. */ }
          return false;
        }
      };
      try {
        const data = await cardPersistWrite('/api/link_card_to_client', body);
        const card = data?.card, version = card?.updated_at, vehicleId = card?.client_vehicle_id;
        if (!mobileCardHasRequiredFields(card) || card.id !== body.card_id || card.client_id !== body.client_id
            || typeof version !== 'string' || !version || version !== version.trim() || version.length > 80
            || typeof vehicleId !== 'string' || vehicleId !== vehicleId.trim()
            || (body.client_vehicle_id && vehicleId !== body.client_vehicle_id)
            || (body.create_vehicle_from_card && (!vehicleId || vehicleId === beforeVehicleId))) throw blocked();
        if (!release()) throw blocked();
        return data;
      } catch (error) {
        if (error?.status >= 400 && error.status < 500 && ![408, 429].includes(error.status)
            && ['validation_error', 'card_update_conflict', 'client_update_conflict', 'client_ambiguous', 'client_vehicle_ambiguous', 'client_vehicle_conflict', 'client_vehicle_id_conflict', 'client_vehicle_reference_conflict', 'not_found'].includes(error.code)
            && release()) throw error;
        throw blocked();
      }
    }

    function adoptPersistedCard(data, payload) {
      const card = data?.card;
      if (!card?.id) return;
      state.boardMutationGeneration += 1;
      const full = data?.meta?.response_mode !== 'compact';
      const activeCard = full ? card : {
        ...(state.activeCard || {}), ...card, description: payload.description,
        tags: (payload.tags || []).map((tag) => tag.label), tag_items: payload.tags || [],
        vehicle_profile: payload.vehicle_profile,
      };
      state.editingId = card.id;
      state.activeCardIsFull = true;
      applySavedCardLocalPatch(card, { cardIsFull: full, payload });
      // Board projection uses a description preview; the editor retains its full
      // confirmed content and revision even when that projection is replaced.
      state.activeCard = activeCard;
      rememberCardModalCleanState(payload);
    }

    async function reconcileCardPersist(checkpoint, isCurrent) {
      const data = await api('/api/get_card?card_id=' + encodeURIComponent(checkpoint.cardId));
      if (!isCurrent()) return null;
      const card = data?.card;
      const confirmed = mobileCardHasRequiredFields(card) && cardSaveRevisionCurrent(card, checkpoint.cardId);
      if (!confirmed || !cardPersistPayloadMatches(card, checkpoint.payload)) {
        // A guarded update can be retried only after this read confirms the old
        // version. A changed version retains the draft and native CAS conflict.
        if (confirmed && checkpoint.uncertain === 'card' && card.updated_at === checkpoint.payload.expected_updated_at) {
          checkpoint.uncertain = '';
        }
        throw new Error('СОХРАНЕНИЕ НЕ ПОДТВЕРЖДЕНО ПРИ ПРОВЕРКЕ КАРТОЧКИ. ЧЕРНОВИК ОСТАЛСЯ В ОКНЕ.');
      }
      const changed = checkpoint.data?.meta?.changed === true || Boolean(card?.updated_at
        && card.updated_at !== (checkpoint.data?.card?.updated_at || checkpoint.payload.expected_updated_at));
      checkpoint.uncertain = '';
      checkpoint.data = { ...data, meta: { ...data?.meta, changed } };
      adoptPersistedCard(checkpoint.data, checkpoint.payload);
      return checkpoint.data;
    }

    function cardCreateAttempt(key) {
      const entropy = window.crypto.getRandomValues(new Uint32Array(4));
      return { key, createBody: { ...JSON.parse(key), idempotency_key: 'ui-card-' + entropy.join('-') } };
    }

    async function requestCardCreation(attempt, checking, isCurrent, verifyByReceipt = false) {
      const body = attempt.createBody;
      const lookup = { ...body, receipt_only: true };
      const request = checking ? lookup : body;
      const response = await cardPersistWrite('/api/create_card', request);
      if (!isCurrent()) return null;
      const created = response?.card;
      // Even a truncated reply can constrain the ID, but cannot confirm a save.
      if (!attempt.cardId && typeof created?.id === 'string' && created.id.trim() === created.id) {
        attempt.cardId = created.id;
      }
      const matches = card => mobileCardHasRequiredFields(card) && !card.archived
        && cardSaveRevisionCurrent(card, card.id)
        && card.client_id === (body.client_id || '') && card.title === body.title.trim()
        && card.column === body.column && card.description === body.description
        && card.created_at === card.updated_at
        && card.client_vehicle_id === card.client_vehicle_id.trim()
        && (body.create_vehicle_from_card ? Boolean(card.client_vehicle_id)
          : card.client_vehicle_id === (body.client_vehicle_id || ''));
      if ((checking && response?.replayed !== true) || !matches(created)
          || attempt.cardId !== created.id) throw new Error();
      // A mobile draft has no client link. Bind its initial ID to the receipt
      // even if another card has identical fields. A lookup already supplies
      // this binding on recovery, so verify that reply with a fresh ID read.
      const byReceipt = verifyByReceipt && !checking;
      const current = byReceipt
        ? await cardPersistWrite('/api/create_card', lookup)
        : await api('/api/get_card?card_id=' + encodeURIComponent(created.id));
      if (!isCurrent()) return null;
      if ((byReceipt && current?.replayed !== true) || !matches(current?.card) || current.card.id !== created.id
          || current.card.client_vehicle_id !== created.client_vehicle_id
          || current.card.updated_at !== created.updated_at) throw new Error();
      return current;
    }

    async function persistNewCard(body, isCurrent) {
      const key = JSON.stringify(body);
      let attempt = state.cardPersistCheckpoint;
      if (attempt && (attempt.key !== key || !attempt.createBody || attempt.busy)) {
        throw new Error('СНАЧАЛА ПРОВЕРЬТЕ ПРЕДЫДУЩЕЕ СОЗДАНИЕ. ПОВТОР ОСТАНОВЛЕН, ЧЕРНОВИК СОХРАНЁН.');
      }
      const checking = Boolean(attempt);
      if (!attempt) {
        if ((body.client_id && !body.expected_client_updated_at) || (body.create_vehicle_from_card && body.client_vehicle_id)) {
          throw new Error('ОБНОВИТЕ ДАННЫЕ КЛИЕНТА И ЗАНОВО ВЫБЕРИТЕ АВТОМОБИЛЬ.');
        }
        attempt = state.cardPersistCheckpoint = cardCreateAttempt(key);
      }
      attempt.busy = true;
      // Only the first call can create. A lost response is resolved exclusively
      // through the original receipt, even if it is unavailable or has expired.
      try {
        const current = await requestCardCreation(attempt, checking, isCurrent);
        if (!current || !isCurrent()) return null;
        state.pendingCardClientVehicleId = current.card.client_vehicle_id;
        state.pendingCreateClientVehicleFromCard = false;
        attempt.data = current;
        adoptPersistedCard(current, body);
        return current;
      } catch (error) {
        if (!isCurrent()) return null;
        if (!checking && !attempt.cardId && cardPersistErrorIsDefinite(error)) {
          state.cardPersistCheckpoint = null;
          throw error;
        }
        throw new Error('СОЗДАНИЕ КАРТОЧКИ НЕ ПОДТВЕРЖДЕНО. ЧЕРНОВИК СОХРАНЁН. ПОВТОРНОЕ НАЖАТИЕ ПРОВЕРИТ КВИТАНЦИЮ.');
      } finally {
        attempt.busy = false;
      }
    }

    async function persistCardPayload(payload) {
      const isCurrent = captureCardSaveWorkspace();
      const clientId = state.pendingCardClientId || '';
      const clientVehicleId = state.pendingCardClientVehicleId || '';
      const createVehicle = Boolean(state.pendingCreateClientVehicleFromCard);
      const cardId = state.editingId;
      if (!cardId) {
        if (!clientId && (clientVehicleId || createVehicle)) {
          throw new Error('ЗАНОВО ВЫБЕРИТЕ КЛИЕНТА И АВТОМОБИЛЬ. ЧЕРНОВИК СОХРАНЁН.');
        }
        return persistNewCard(clientId ? { ...payload, client_id: clientId, client_vehicle_id: clientVehicleId,
          expected_client_updated_at: state.pendingCardClientVersion, create_vehicle_from_card: createVehicle,
          sync_vehicle_fields: true } : payload, isCurrent);
      }
      requireCardLinkSettled(cardId);
      const active = state.activeCard;
      if (active?.id !== cardId || active.client_id !== clientId
          || active.client_vehicle_id !== clientVehicleId || createVehicle) {
        throw new Error('КЛИЕНТ ИЛИ АВТОМОБИЛЬ НЕ ПОДТВЕРЖДЕНЫ В КАРТОЧКЕ. ПРОВЕРЬТЕ СВЯЗЬ; ЧЕРНОВИК СОХРАНЁН.');
      }
      let checkpoint = state.cardPersistCheckpoint;
      const key = cardPersistPayloadKey(payload);
      if (checkpoint?.uncertain) {
        await reconcileCardPersist(checkpoint, isCurrent);
        if (!isCurrent()) return null;
      }
      if (!checkpoint?.data || checkpoint.key !== key) {
        checkpoint = { cardId, key, payload, data: null, uncertain: '' };
        state.cardPersistCheckpoint = checkpoint;
        let data;
        try {
          data = await cardPersistWrite('/api/update_card', { card_id: cardId, ...payload, response_mode: 'compact' });
        } catch (error) {
          if (!isCurrent()) return null;
          if (cardPersistErrorIsDefinite(error)) {
            state.cardPersistCheckpoint = null;
            if (error.status === 409 && error.code === 'card_update_conflict') {
              els.cardSaveConflict?.classList.remove('hidden');
            }
            throw error;
          }
          checkpoint.uncertain = 'card';
          return reconcileCardPersist(checkpoint, isCurrent);
        }
        if (!isCurrent()) return null;
        if (!cardUpdateResponseValid(data, cardId, payload, 'compact')) {
          checkpoint.uncertain = 'card';
          throw new Error('СЕРВЕР НЕ ПОДТВЕРДИЛ КАРТОЧКУ И ЕЁ ВЕРСИЮ. ЧЕРНОВИК ОСТАЛСЯ В ОКНЕ.');
        }
        checkpoint.data = data;
        adoptPersistedCard(data, payload);
      }
      return checkpoint.data;
    }

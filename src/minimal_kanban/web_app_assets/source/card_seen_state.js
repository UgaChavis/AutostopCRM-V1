    function applyCardSeenMarkers(card) {
      const currentCard = snapshotCardById(card?.id);
      if (!currentCard || String(currentCard.updated_at || '') !== String(card.updated_at || '')) return false;
      const markers = { is_unread: Boolean(card.is_unread), has_unseen_update: Boolean(card.has_unseen_update) };
      const nextCard = { ...currentCard, ...markers };
      if (Array.isArray(state.snapshot?.cards)) state.snapshot.cards = state.snapshot.cards.map((item) => item.id === card.id ? nextCard : item);
      if (Array.isArray(state.archiveCards)) state.archiveCards = state.archiveCards.map((item) => item.id === card.id ? nextCard : item);
      if (state.activeCard?.id === card.id && state.activeCard.updated_at === card.updated_at) {
        state.activeCard = { ...state.activeCard, ...markers };
      }
      if (state.mobileCard?.id === card.id && state.mobileCard.updated_at === card.updated_at) {
        state.mobileCard = { ...state.mobileCard, ...markers };
      }
      replaceBoardCardElement(nextCard);
      if (els.archiveModal?.classList.contains('is-open')) renderArchive();
      return true;
    }

    function hasConfirmedCardSeenReceipt(cardId) {
      const receipt = state.cardSeenSuppressions.get(cardId);
      if (receipt?.pending !== false || !receipt.updated_at
          || receipt.generation !== state.viewerStateGeneration || receipt.session !== state.operatorSessionToken) return false;
      const views = [snapshotCardById(cardId), state.activeCard, state.mobileCard].filter(card => card?.id === cardId);
      return views.length > 0
        && views.every(card => card.updated_at === receipt.updated_at && !card.is_unread && !card.has_unseen_update);
    }

    async function markCardSeen(cardId, { force = false, expectedUpdatedAt } = {}) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const isCurrent = () => viewerStateGeneration === state.viewerStateGeneration && operatorSessionToken === state.operatorSessionToken;
      const opened = state.activeCard?.id === normalizedCardId ? state.activeCard
        : state.mobileCard?.id === normalizedCardId ? state.mobileCard : null;
      const currentCard = (force && opened) || snapshotCardById(normalizedCardId) || opened;
      // A timer belongs to the revision the viewer actually saw, even after closing the editor.
      if (!currentCard?.updated_at || (expectedUpdatedAt !== undefined && expectedUpdatedAt !== currentCard.updated_at)) return;
      const desktopOrderPending = state.activeCard?.id === normalizedCardId
        && (state.repairOrderOpenRequest || state.repairOrderMutationRequest || state.inventoryMaterialSaving);
      const mobileOrderPending = state.mobileRepairOrderCardId === normalizedCardId && state.mobileRepairOrderSaveRequest;
      if (state.cardSaveInFlight || desktopOrderPending || mobileOrderPending) {
        deferCardSeen(normalizedCardId, { force, expectedUpdatedAt: currentCard.updated_at });
        return;
      }
      if (!force && currentCard && !currentCard.is_unread && !currentCard.has_unseen_update) return;
      if (state.unreadSeenInFlight.has(normalizedCardId)) return;
      if (force && hasConfirmedCardSeenReceipt(normalizedCardId)) return;
      if (!force) markCardSeenOptimistically(normalizedCardId);
      const suppression = state.cardSeenSuppressions.get(normalizedCardId);
      state.unreadSeenInFlight.add(normalizedCardId);
      try {
        const data = await cardPersistWrite('/api/mark_card_seen', { card_id: normalizedCardId, expected_updated_at: currentCard?.updated_at, actor_name: state.actor, source: 'ui' });
        if (isCurrent() && data?.card && applyCardSeenMarkers(data.card)) {
          state.cardSeenSuppressions.delete(normalizedCardId);
          recordCardSeenSuppression(normalizedCardId, data.card.updated_at, { confirmed: true });
        }
      } catch (_) {
        if (!isCurrent()) return;
        if (state.cardSeenSuppressions.get(normalizedCardId) === suppression) state.cardSeenSuppressions.delete(normalizedCardId);
        try {
          // A lost response may still have committed. Reconcile personal markers
          // without replacing title, position, revision or the editor's draft.
          const readback = await api('/api/get_card?card_id=' + encodeURIComponent(normalizedCardId));
          if (isCurrent() && readback?.card && applyCardSeenMarkers(readback.card)
              && !readback.card.is_unread && !readback.card.has_unseen_update) {
            state.cardSeenSuppressions.delete(normalizedCardId);
            recordCardSeenSuppression(normalizedCardId, readback.card.updated_at, { confirmed: true });
          }
        } catch (_) {
          if (isCurrent() && suppression) applyCardSeenMarkers({ id: normalizedCardId, ...suppression });
        }
      } finally {
        if (isCurrent()) state.unreadSeenInFlight.delete(normalizedCardId);
      }
    }

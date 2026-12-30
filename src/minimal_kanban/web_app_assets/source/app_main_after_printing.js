
    function openFilePickerFromDropzone() {
      if (!requireSavedCardForFiles()) return;
      els.fileInput.click();
    }

    function handleFileDropzoneKeydown(event) {
      const isPasteShortcut = (event.ctrlKey || event.metaKey) && String(event.key || '').toLowerCase() === 'v';
      if (isPasteShortcut) return;
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        openFilePickerFromDropzone();
        return;
      }
      if (event.key.length === 1 || event.key === 'Backspace' || event.key === 'Delete') {
        event.preventDefault();
      }
    }

    function handleFileDropzoneBeforeInput(event) {
      if (event.inputType && event.inputType.startsWith('insert')) event.preventDefault();
    }

    function handleFileDropzoneInput() {
      els.fileDropzone.textContent = '';
    }

    function handleFileDropzoneDragEnter(event) {
      if (!event.dataTransfer) return;
      event.preventDefault();
      if (!state.editingId) return;
      els.fileDropzone.classList.add('is-active');
    }

    function handleFileDropzoneDragOver(event) {
      if (!event.dataTransfer) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = state.editingId ? 'copy' : 'none';
      if (!state.editingId) return;
      els.fileDropzone.classList.add('is-active');
    }

    function handleFileDropzoneDragLeave(event) {
      if (!(event.target instanceof HTMLElement)) return;
      if (event.target !== els.fileDropzone) return;
      els.fileDropzone.classList.remove('is-active');
    }

    async function handleFileDropzoneDrop(event) {
      if (!event.dataTransfer) return;
      event.preventDefault();
      if (!requireSavedCardForFiles()) {
        els.fileDropzone.classList.remove('is-active');
        return;
      }
      await uploadProvidedFiles(filesFromTransfer(event.dataTransfer));
    }

    async function handleFileDropzonePaste(event) {
      event.preventDefault();
      if (!requireSavedCardForFiles()) return;
      const files = filesFromTransfer(event.clipboardData, { includeText: true });
      if (!files.length) {
        setStatus('В БУФЕРЕ НЕТ ФАЙЛА ИЛИ ТЕКСТА ДЛЯ ВЛОЖЕНИЯ.', true);
        return;
      }
      await uploadProvidedFiles(files);
    }

    function handleCardSeenPointerOver(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const card = target.closest('.card');
      if (!card) return;
      const hasUnreadMarker = card.dataset.unread === 'true';
      const hasUpdatedMarker = card.dataset.updatedUnseen === 'true';
      if (!hasUnreadMarker && !hasUpdatedMarker) return;
      const relatedTarget = event.relatedTarget;
      if (relatedTarget instanceof HTMLElement && card.contains(relatedTarget)) return;
      // Closing a modal can raise pointerover beneath a stationary cursor.
      card.addEventListener('pointermove', beginCardSeenHover, { once: true });
    }

    function beginCardSeenHover(event) {
      const card = event.currentTarget;
      scheduleCardSeen(card.dataset.cardId);
    }

    function handleCardSeenPointerOut(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const card = target.closest('.card');
      if (!card) return;
      const relatedTarget = event.relatedTarget;
      if (relatedTarget instanceof HTMLElement && card.contains(relatedTarget)) return;
      card.removeEventListener('pointermove', beginCardSeenHover);
      clearUnreadHoverTimer(card.dataset.cardId);
    }

    function handleBoardCardDragStart(event) {
      if (state.mobileLite) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const card = target.closest('.card');
      if (!card) return;
      if (card.dataset.virtualCard === 'true') {
        event.preventDefault();
        finishCardDrag();
        return;
      }
      state.boardDragCardId = card.dataset.cardId || '';
      card.classList.add('is-dragging');
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', state.boardDragCardId);
      }
    }

    function handleBoardColumnDragStart(event) {
      if (state.mobileLite) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.closest('.card')) return;
      if (target.closest('button, input, textarea, select, a, label')) return;
      const column = target.closest('.column');
      if (!(column instanceof HTMLElement)) return;
      if (column.dataset.virtualColumn) {
        event.preventDefault();
        finishColumnDrag();
        return;
      }
      state.boardDragColumnId = column.dataset.columnId || '';
      column.classList.add('is-column-dragging');
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('application/x-kanban-column', state.boardDragColumnId);
      }
    }

    function handleBoardCardDragOver(event) {
      if (state.mobileLite) return;
      const draggedCardId = state.boardDragCardId || event.dataTransfer?.getData('text/plain') || '';
      if (!draggedCardId) return;
      const rawTarget = event.target;
      const target = rawTarget instanceof Element
        ? rawTarget
        : (rawTarget instanceof Node ? rawTarget.parentElement : null);
      if (!(target instanceof Element)) return;
      const column = target.closest('.column');
      if (!column) {
        clearCardDropState();
        return;
      }
      if (column.dataset.virtualColumn) {
        clearCardDropState();
        return;
      }
      event.preventDefault();
      updateBoardDragAutoScroll(event.clientX, event.clientY);
      const beforeCardId = resolveDropBeforeCardId(column, event.clientY, draggedCardId);
      updateCardDropState(column, beforeCardId);
    }

    function handleBoardColumnDragOver(event) {
      if (state.mobileLite) return;
      const draggedColumnId = state.boardDragColumnId || event.dataTransfer?.getData('application/x-kanban-column') || '';
      if (!draggedColumnId) return;
      const target = event.target instanceof Element
        ? event.target
        : (event.target instanceof Node ? event.target.parentElement : null);
      if (!(target instanceof Element)) return;
      const column = target.closest('.column');
      if (!(column instanceof HTMLElement)) {
        clearColumnDropState();
        return;
      }
      if (column.dataset.virtualColumn) {
        clearColumnDropState();
        return;
      }
      const hoveredColumnId = String(column.dataset.columnId || '').trim();
      if (!hoveredColumnId || hoveredColumnId === draggedColumnId) {
        clearColumnDropState();
        return;
      }
      event.preventDefault();
      updateBoardDragAutoScroll(event.clientX, event.clientY);
      state.boardDropBeforeColumnId = resolveDropBeforeColumnId(column, event.clientX, draggedColumnId);
      document.querySelectorAll('.column.is-column-drop-target').forEach((item) => item.classList.remove('is-column-drop-target'));
      column.classList.add('is-column-drop-target');
    }

    function handleBoardCardDragLeave(event) {
      if (state.mobileLite) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const column = target.closest('.column');
      if (!column) return;
      const relatedTarget = event.relatedTarget;
      if (relatedTarget instanceof HTMLElement && column.contains(relatedTarget)) return;
      clearCardDropState();
    }

    function handleBoardColumnDragLeave(event) {
      if (state.mobileLite) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const column = target.closest('.column');
      if (!column) return;
      const relatedTarget = event.relatedTarget;
      if (relatedTarget instanceof HTMLElement && column.contains(relatedTarget)) return;
      clearColumnDropState();
    }

    async function handleBoardCardDrop(event) {
      if (state.mobileLite) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const column = target.closest('.column');
      if (!column) return;
      if (column.dataset.virtualColumn) {
        finishCardDrag();
        return;
      }
      event.preventDefault();
      const cardId = state.boardDragCardId || event.dataTransfer?.getData('text/plain') || '';
      const columnId = column.dataset.columnId || '';
      const beforeCardId = resolveDropBeforeCardId(column, event.clientY, cardId);
      finishCardDrag();
      if (cardId && columnId) {
        await moveCard(cardId, columnId, beforeCardId);
      } else {
        finishCardDrag();
      }
    }

    async function handleBoardColumnDrop(event) {
      if (state.mobileLite) return;
      const draggedColumnId = state.boardDragColumnId || event.dataTransfer?.getData('application/x-kanban-column') || '';
      if (!draggedColumnId) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) {
        finishColumnDrag();
        return;
      }
      const column = target.closest('.column');
      if (!(column instanceof HTMLElement)) {
        finishColumnDrag();
        return;
      }
      if (column.dataset.virtualColumn) {
        finishColumnDrag();
        return;
      }
      event.preventDefault();
      const hoveredColumnId = String(column.dataset.columnId || '').trim();
      const beforeColumnId = state.boardDropBeforeColumnId || resolveDropBeforeColumnId(column, event.clientX, draggedColumnId);
      if (hoveredColumnId && hoveredColumnId !== draggedColumnId) {
        await moveColumn(draggedColumnId, beforeColumnId);
      } else {
        finishColumnDrag();
      }
    }

    document.addEventListener('click', async (event) => {
      const rawTarget = event.target;
      const target = rawTarget instanceof Element
        ? rawTarget
        : (rawTarget instanceof Node ? rawTarget.parentElement : null);
      if (!(target instanceof Element)) return;
      const closeTrigger = target.closest('[data-close]');
      if (closeTrigger instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        closeNamedModal(closeTrigger.dataset.close);
        return;
      }
      const tabTrigger = target.closest('[data-tab]');
      if (tabTrigger instanceof HTMLElement) setTab(tabTrigger.dataset.tab);
      const cardJournalLoadMoreTrigger = target.closest('[data-card-journal-load-more]');
      if (cardJournalLoadMoreTrigger instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        handleCardJournalLoadMore(cardJournalLoadMoreTrigger);
        return;
      }
      const linkClientTarget = target.closest('[data-link-client]');
      if (linkClientTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await linkActiveCardToClient(linkClientTarget.dataset.linkClient);
        return;
      }
      const closeClientSuggestionsTarget = target.closest('[data-close-client-suggestions]');
      if (closeClientSuggestionsTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        hideClientSuggestions();
        return;
      }
      const selectClientVehicleTarget = target.closest('[data-select-client-vehicle]');
      if (selectClientVehicleTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await chooseClientSuggestion(
          selectClientVehicleTarget.dataset.clientId,
          selectClientVehicleTarget.dataset.selectClientVehicle,
        );
        return;
      }
      const selectClientNewVehicleTarget = target.closest('[data-select-client-new-vehicle]');
      if (selectClientNewVehicleTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await chooseClientSuggestion(selectClientNewVehicleTarget.dataset.selectClientNewVehicle, '', { createNewVehicle: true });
        return;
      }
      const loadClientVehiclesTarget = target.closest('[data-load-client-vehicles]');
      if (loadClientVehiclesTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await loadClientSuggestionVehicles(loadClientVehiclesTarget.dataset.loadClientVehicles);
        return;
      }
      const selectClientSuggestionTarget = target.closest('[data-client-suggestion], [data-select-client-suggestion]');
      if (selectClientSuggestionTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await chooseClientSuggestion(
          selectClientSuggestionTarget.dataset.clientSuggestion
            || selectClientSuggestionTarget.dataset.selectClientSuggestion,
        );
        return;
      }
      const openCardClientCreateTarget = target.closest('[data-open-card-client-create]');
      if (openCardClientCreateTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        openCardClientCreateModal();
        return;
      }
      const saveCardClientCreateTarget = target.closest('[data-card-client-create-save]');
      if (saveCardClientCreateTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await saveCardClientFromPopup();
        return;
      }
      const addCardClientPhoneTarget = target.closest('[data-card-client-phone-add]');
      if (addCardClientPhoneTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        addCardClientCreatePhoneField();
        return;
      }
      const removeCardClientPhoneTarget = target.closest('[data-card-client-phone-remove]');
      if (removeCardClientPhoneTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        removeCardClientCreatePhoneField(removeCardClientPhoneTarget.dataset.cardClientPhoneRemove);
        return;
      }
      const createClientSuggestionTarget = target.closest('[data-client-suggest-create]');
      if (createClientSuggestionTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await createClientFromCardSuggestion();
        return;
      }
      const addVehiclePhoneTarget = target.closest('[data-vehicle-phone-add]');
      if (addVehiclePhoneTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        addVehicleCustomerPhoneField();
        return;
      }
      const removeVehiclePhoneTarget = target.closest('[data-vehicle-phone-remove]');
      if (removeVehiclePhoneTarget instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        removeVehicleCustomerPhoneField(removeVehiclePhoneTarget.dataset.vehiclePhoneRemove);
        return;
      }
      if (els.clientMatchPanel?.classList.contains('is-visible') && !target.closest('#clientMatchPanel') && !target.closest('[data-vehicle-field-input="customer_name"]') && !target.closest('[data-vehicle-field-input="customer_phone"]') && !target.closest('[data-vehicle-field-input="vin"]') && !target.closest('[data-vehicle-field-input="registration_plate"]')) {
        hideClientSuggestions();
      }
      const openRepairOrderModalTarget = target.closest('[data-open-repair-order-modal]');
      if (openRepairOrderModalTarget) {
        event.preventDefault();
        event.stopPropagation();
        if (!els.repairOrderModal.classList.contains('is-open')) openRepairOrderModal();
        return;
      }
      const openRepairOrderCardTarget = target.closest('[data-open-repair-order-card]');
      if (openRepairOrderCardTarget) {
        await openRepairOrderCard(openRepairOrderCardTarget.dataset.openRepairOrderCard, {
          parentLayer: repairOrderParentLayerFromTrigger(openRepairOrderCardTarget),
        });
        return;
      }
      const addRepairOrderRowButton = target.closest('[data-add-repair-order-row]');
      if (addRepairOrderRowButton) {
        await addRepairOrderRow(addRepairOrderRowButton.dataset.addRepairOrderRow);
        return;
      }
      const workSalaryGearButton = target.closest('[data-repair-order-work-salary-gear]');
      if (workSalaryGearButton) {
        event.preventDefault();
        event.stopPropagation();
        openRepairOrderWorkSalaryPopover(workSalaryGearButton);
        return;
      }
      const workSalaryApplyButton = target.closest('[data-repair-order-work-salary-apply]');
      if (workSalaryApplyButton) {
        event.preventDefault();
        event.stopPropagation();
        applyRepairOrderWorkSalaryPopover();
        return;
      }
      const workSalaryResetButton = target.closest('[data-repair-order-work-salary-reset]');
      if (workSalaryResetButton) {
        event.preventDefault();
        event.stopPropagation();
        resetRepairOrderWorkSalaryOverride();
        return;
      }
      if (els.repairOrderWorkSalaryPopover?.classList.contains('is-open') && !target.closest('#repairOrderWorkSalaryPopover')) {
        closeRepairOrderWorkSalaryPopover();
      }
      const extraColumnDetachButton = target.closest('[data-extra-column-detach-toggle]');
      if (extraColumnDetachButton instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await toggleExtraBoardColumnDetached();
        return;
      }
      const removeRepairOrderRowButton = target.closest('[data-remove-repair-order-row]');
      if (removeRepairOrderRowButton) {
        removeRepairOrderRow(
          removeRepairOrderRowButton.dataset.removeRepairOrderRow,
          finiteNumber(removeRepairOrderRowButton.dataset.rowIndex, -1)
        );
        return;
      }
      const renameColumnButton = target.closest('[data-rename-column]');
      if (renameColumnButton) {
        await renameColumnFromButton(renameColumnButton);
        return;
      }
      const deleteColumnButton = target.closest('[data-delete-column]');
      if (deleteColumnButton) {
        await deleteColumnFromButton(deleteColumnButton);
        return;
      }
      const createColumnTrigger = target.closest('[data-create-column]');
      if (createColumnTrigger instanceof HTMLElement) {
        event.preventDefault();
        event.stopPropagation();
        await createColumnFromBoard();
        return;
      }
      const createInTrigger = target.closest('[data-create-in]');
      if (createInTrigger instanceof HTMLElement) openNewCardInColumn(createInTrigger.dataset.createIn);
      if (await handleAuxiliaryBoardClick(target, event)) return;
      if (await handleCardWorkspaceClick(target)) return;
    });

    document.addEventListener('pointerover', handleCardSeenPointerOver);
    document.addEventListener('pointerout', handleCardSeenPointerOut);
    document.addEventListener('dragstart', handleBoardColumnDragStart);
    document.addEventListener('dragstart', handleBoardCardDragStart);
    document.addEventListener('dragover', handleBoardColumnDragOver);
    document.addEventListener('dragover', handleBoardCardDragOver);
    document.addEventListener('dragleave', handleBoardColumnDragLeave);
    document.addEventListener('dragleave', handleBoardCardDragLeave);
    document.addEventListener('drop', handleBoardColumnDrop);
    document.addEventListener('drop', handleBoardCardDrop);
    document.addEventListener('dragend', finishBoardDrag);
    els.boardScroll.addEventListener('pointerdown', beginBoardPan);
    els.boardScroll.addEventListener('pointermove', moveBoardPan);
    els.boardScroll.addEventListener('pointerup', endBoardPan);
    els.boardScroll.addEventListener('pointercancel', endBoardPan);
    els.boardScroll.addEventListener('lostpointercapture', endBoardPan);
    window.addEventListener('resize', () => { adjustBoardBounds(); });
    document.addEventListener('pointerdown', beginStickyDrag);
    document.addEventListener('pointermove', moveStickyDrag);
    document.addEventListener('pointerup', endStickyDrag);
    document.addEventListener('pointercancel', endStickyDrag);
    document.addEventListener('pointerdown', beginExtraBoardColumnDrag);
    document.addEventListener('pointermove', moveExtraBoardColumnDrag);
    document.addEventListener('pointerup', endExtraBoardColumnDrag);
    document.addEventListener('pointercancel', endExtraBoardColumnDrag);

    function remountElement(key) {
      const element = els[key];
      if (!element) return null;
      const clone = element.cloneNode(true);
      element.replaceWith(clone);
      els[key] = clone;
      return clone;
    }

    remountElement('identitySave');
    remountElement('operatorButton');
    remountElement('operatorLogoutButton');
    remountElement('operatorAdminButton');
    remountElement('adminSaveUserButton');
    remountElement('operatorUserEmployeeSaveButton');
    remountElement('operatorUserEmployeeClearButton');
    remountElement('operatorUserEmployeeCancelButton');
    remountElement('sharedFilesButton');
    remountElement('sharedFilesUploadButton');
    remountElement('sharedFilesOpenButton');
    remountElement('sharedFilesDownloadButton');
    remountElement('sharedFilesRenameButton');
    remountElement('sharedFilesCopyButton');
    remountElement('sharedFilesPasteButton');
    remountElement('sharedFilesDeleteButton');
    remountElement('sharedFilesContextMenu');
    remountElement('cashboxesButton');
    remountElement('inventoryButton');
    remountElement('inventoryPositionsTab');
    remountElement('inventoryMovementsTab');
    remountElement('inventoryStockFilter');
    remountElement('inventoryMovementsRefreshButton');
    remountElement('inventoryNewButton');
    remountElement('inventorySaveButton');
    remountElement('inventoryReplenishButton');
    remountElement('employeesButton');
    remountElement('cashboxJournalButton');
    remountElement('cashboxJournalLedgerButton');
    remountElement('cashboxJournalStatsButton');
    remountElement('cashboxJournalDownloadButton');
    remountElement('cashboxCancelDismissButton');
    remountElement('cashboxCancelConfirmButton');
    remountElement('cashboxCancelReasonInput');
    remountElement('cashboxIncomeButton');
    remountElement('cashboxTransferButton');
    remountElement('cashboxExpenseButton');
    remountElement('repairOrderInventoryToggleButton');
    remountElement('repairOrderInventoryFillButton');
    remountElement('repairOrderInventoryIssueButton');
    remountElement('repairOrderInventoryReturnButton');
    configureOperatorIdentityUi();

    els.identitySave.addEventListener('click', loginOperator);
    els.identityInput.addEventListener('keydown', handleIdentityInputKeydown);
    els.identityInput.addEventListener('input', handleIdentityCredentialInput);
    if (els.identityPassword) {
      els.identityPassword.addEventListener('keydown', handleIdentityPasswordKeydown);
      els.identityPassword.addEventListener('input', handleIdentityCredentialInput);
    }
    window.__AUTOSTOP_UI_BOUND__ = true;
    els.operatorButton.addEventListener('click', openOperatorWorkspace);
    els.operatorLogoutButton.addEventListener('click', logoutOperator);
    els.operatorAdminButton.addEventListener('click', openOperatorAdminModal);
    els.adminSaveUserButton.addEventListener('click', saveOperatorUser);
    els.adminUserLogin.addEventListener('input', () => {
      claimOperatorUserEditorIntent();
      const normalizedUsername = String(els.adminUserLogin.value || '').trim().toUpperCase();
      if (
        state.operatorPermissionEditorUsername
        && state.operatorPermissionEditorUsername !== normalizedUsername
      ) {
        state.operatorPermissionEditorUsername = '';
        if (els.adminUserSalaryBalanceReset) els.adminUserSalaryBalanceReset.checked = false;
        if (els.adminUserEmployeesCashboxesAccess) els.adminUserEmployeesCashboxesAccess.checked = false;
      }
    });
    els.adminUsersList.addEventListener('click', handleAdminUsersListClick);
    els.operatorUserEmployeeSaveButton?.addEventListener('click', () => saveOperatorEmployeeBinding());
    els.operatorUserEmployeeClearButton?.addEventListener('click', () => saveOperatorEmployeeBinding(''));
    els.operatorUserEmployeeCancelButton?.addEventListener('click', closeOperatorEmployeeBinding);

    els.boardSettingsButton.addEventListener('click', openBoardSettings);
    els.archiveButton.addEventListener('click', openArchiveModal);
    els.archiveSearchInput?.addEventListener('input', () => {
      state.archiveQuery = String(els.archiveSearchInput?.value || '').trim();
      renderArchive();
    });
    els.repairOrdersButton.addEventListener('click', openRepairOrdersModal);
    els.sharedFilesButton.addEventListener('click', openSharedFilesModal);
    els.cardAgentButton.addEventListener('click', runFullCardEnrichment);
    els.cashboxesButton.addEventListener('click', openCashboxesModal);
    els.inventoryButton?.addEventListener('click', openInventoryModal);
    els.employeesButton.addEventListener('click', openEmployeesModal);
    els.repairOrdersOpenTab.addEventListener('click', () => setRepairOrdersFilter('open'));
    els.repairOrdersReadyTab.addEventListener('click', () => setRepairOrdersFilter('ready'));
    els.repairOrdersClosedTab.addEventListener('click', () => setRepairOrdersFilter('closed'));
    els.repairOrdersSearchInput.addEventListener('input', handleRepairOrdersSearchInput);
    els.repairOrdersTableHead.addEventListener('click', handleRepairOrdersSearchFieldClick);
    els.repairOrdersSortBy.addEventListener('change', handleRepairOrdersSortChange);
    els.repairOrdersSortDir.addEventListener('change', handleRepairOrdersSortChange);
    els.boardSearchInput.addEventListener('input', scheduleBoardSearch);
    els.boardSearchInput.addEventListener('focus', openBoardSearchOnFocus);
    els.boardSearchInput.addEventListener('click', openBoardSearchOnFocus);
    els.boardSearchInput.addEventListener('keydown', handleBoardSearchKeydown);
    els.boardSearchClearButton.addEventListener('click', () => {
      clearBoardSearchState();
      els.boardSearchInput.focus();
    });
    els.boardSearchResults.addEventListener('click', handleBoardSearchResultsClick);
    document.addEventListener('click', handleBoardSearchDocumentClick);
    document.addEventListener('keydown', handleModalStackKeydown);
    els.cashboxJournalButton.addEventListener('click', openCashJournalModal);
    if (els.cashboxJournalLedgerButton) {
      els.cashboxJournalLedgerButton.addEventListener('click', handleCashJournalModeClick);
      els.cashboxJournalLedgerButton.addEventListener('keydown', handleCashJournalModeKeydown);
    }
    if (els.cashboxJournalStatsButton) {
      els.cashboxJournalStatsButton.addEventListener('click', handleCashJournalModeClick);
      els.cashboxJournalStatsButton.addEventListener('keydown', handleCashJournalModeKeydown);
    }
    els.cashboxJournalText.addEventListener('click', handleCashJournalStatsPeriodClick);
    els.cashboxJournalText.addEventListener('click', handleCashJournalLoadMoreClick);
    els.cashboxJournalDownloadButton.addEventListener('click', downloadCashJournal);
    els.sharedFilesUploadButton.addEventListener('click', () => els.sharedFilesInput.click());
    bindFilePicker(els.sharedFilesInput, () => captureViewerRequestContext().isCurrent, uploadSharedFiles);
    els.sharedFilesOpenButton.addEventListener('click', openActiveSharedFile);
    els.sharedFilesDownloadButton.addEventListener('click', downloadActiveSharedFile);
    els.sharedFilesRenameButton.addEventListener('click', renameActiveSharedFile);
    els.sharedFilesCopyButton.addEventListener('click', copyActiveSharedFile);
    els.sharedFilesPasteButton.addEventListener('click', () => pasteSharedFile());
    els.sharedFilesDeleteButton.addEventListener('click', deleteActiveSharedFile);
    els.sharedFilesDesktop.addEventListener('click', handleSharedFilesDesktopClick);
    els.sharedFilesDesktop.addEventListener('dblclick', handleSharedFilesDesktopDoubleClick);
    els.sharedFilesDesktop.addEventListener('contextmenu', handleSharedFilesContextMenu);
    els.sharedFilesDesktop.addEventListener('paste', handleSharedFilesPaste);
    els.sharedFilesDesktop.addEventListener('dragover', handleSharedFilesDragOver);
    els.sharedFilesDesktop.addEventListener('dragleave', handleSharedFilesDragLeave);
    els.sharedFilesDesktop.addEventListener('drop', handleSharedFilesDrop);
    els.sharedFilesDesktop.addEventListener('pointerdown', beginSharedFileDrag);
    els.sharedFilesDesktop.addEventListener('pointermove', moveSharedFileDrag);
    els.sharedFilesDesktop.addEventListener('pointerup', finishSharedFileDrag);
    els.sharedFilesDesktop.addEventListener('pointercancel', finishSharedFileDrag);
    els.sharedFilesContextMenu.addEventListener('click', handleSharedFilesContextMenuClick);
    document.addEventListener('click', handleSharedFilesDocumentClick);
    document.addEventListener('keydown', handleSharedFilesGlobalKeydown);
    els.cashboxCancelDismissButton?.addEventListener('click', closeCashboxCancelPopover);
    els.cashboxCancelConfirmButton?.addEventListener('click', submitCashboxTransactionCancellation);
    els.cashboxCancelReasonInput?.addEventListener('input', () => setCashboxCancelReasonInvalid(false));
    els.cashboxIncomeButton.addEventListener('click', () => createCashboxTransaction('income'));
    els.cashboxTransferButton.addEventListener('click', createCashboxTransfer);
    els.cashboxExpenseButton.addEventListener('click', () => createCashboxTransaction('expense'));
    els.cashboxTransferTargets.addEventListener('click', handleCashboxTransferTargetsClick);
    els.cashboxTransferConfirmButton.addEventListener('click', submitCashboxTransfer);
    els.cashboxTransferAmountInput.addEventListener('input', handleCashboxTransferAmountInput);
    els.cashboxTransferNoteInput.addEventListener('input', handleCashboxTransferNoteInput);
    els.cashboxNoteInput.addEventListener('input', handleCashboxNoteInput);
    els.cashboxesList.addEventListener('click', handleCashboxesListClick);
    els.cashboxTransactions.addEventListener('click', handleCashboxTransactionsClick);
    els.cashboxesList.addEventListener('keydown', handleCashboxesListKeydown);
    els.cashboxesList.addEventListener('dragstart', handleCashboxesListDragStart);
    els.cashboxesList.addEventListener('dragover', handleCashboxesListDragOver);
    els.cashboxesList.addEventListener('drop', handleCashboxesListDrop);
    els.cashboxesList.addEventListener('dragend', handleCashboxesListDragEnd);
    els.cashboxAmountInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        if (!els.cashboxIncomeButton.disabled) createCashboxTransaction('income');
      }
    });
    els.inventoryNewButton?.addEventListener('click', resetInventoryForm);
    els.inventoryPositionsTab?.addEventListener('click', () => setInventoryView('positions'));
    els.inventoryMovementsTab?.addEventListener('click', () => setInventoryView('movements'));
    els.inventoryStockFilter?.addEventListener('change', handleInventoryStockFilterChange);
    els.inventoryMovementsRefreshButton?.addEventListener('click', () => loadInventoryMovements({ force: true }));
    els.inventorySearchInput?.addEventListener('input', handleInventorySearchInput);
    els.inventoryItemsList?.addEventListener('click', handleInventoryItemsClick);
    [
      els.inventoryNameInput,
      els.inventoryCatalogInput,
      els.inventoryUnitSelect,
      els.inventoryCostPriceInput,
      els.inventorySalePriceInput,
    ].forEach((field) => {
      field?.addEventListener('input', handleInventoryFormInput);
      field?.addEventListener('change', handleInventoryFormInput);
    });
    els.inventorySaveButton?.addEventListener('click', saveInventoryItem);
    els.inventoryReplenishButton?.addEventListener('click', replenishInventoryItem);
    els.gptWallBoardTab.addEventListener('click', () => setGptWallView('board_content'));
    els.gptWallEventsTab.addEventListener('click', () => setGptWallView('event_log'));
    els.gptWallRefresh.addEventListener('click', refreshGptWallView);
    els.boardScaleInput.addEventListener('input', handleBoardScaleInput);
    els.boardScaleInput.addEventListener('change', persistBoardScaleChange);
    els.boardScaleReset.addEventListener('click', resetBoardScaleToDefault);
    els.openDisplayDashboardButton?.addEventListener('click', openDisplayDashboard);
    els.openModuleMapSettingsButton?.addEventListener('click', openModuleMap);
    els.openManagerStructureSettingsButton?.addEventListener('click', openManagerStructure);
    els.editDisplayDashboardMessageButton?.addEventListener('click', openDisplayDashboardMessageEditor);
    els.displayDashboardMessageToolbar?.addEventListener('mousedown', (event) => {
      if (event.target.closest('button')) event.preventDefault();
    });
    els.displayDashboardMessageToolbar?.addEventListener('click', handleDisplayDashboardToolbarClick);
    ['input', 'keyup', 'mouseup'].forEach((eventName) => {
      els.displayDashboardMessageEditor?.addEventListener(eventName, rememberDisplayDashboardSelection);
    });
    els.displayDashboardEmojiPalette?.addEventListener('mousedown', (event) => event.preventDefault());
    els.displayDashboardEmojiPalette?.addEventListener('click', handleDisplayDashboardToolbarClick);
    els.displayDashboardFontSize?.addEventListener('change', handleDisplayDashboardFontSize);
    els.displayDashboardEmojiButton?.addEventListener('click', toggleDisplayDashboardEmojiPalette);
    bindFilePicker(els.displayDashboardImageInput, () => {
      const viewer = captureViewerRequestContext();
      const draft = state.displayDashboardContextGeneration;
      return () => viewer.isCurrent() && state.displayDashboardContextGeneration === draft;
    }, addDisplayDashboardImages);
    els.displayDashboardMessageImages?.addEventListener('click', removeDisplayDashboardImage);
    els.displayDashboardMessageSaveButton?.addEventListener('click', saveDisplayDashboardMessage);
    els.extraBoardColumnToggleButton?.addEventListener('click', toggleExtraBoardColumn);
    els.partsStoreColumnToggleButton?.addEventListener('click', togglePartsStoreColumn);
    els.extraBoardColumnFilterButton?.addEventListener('click', toggleExtraBoardColumnFilterSettings);
    els.extraBoardColumnFilterSaveButton?.addEventListener('click', saveExtraBoardColumnFilterSettings);
    els.signalDaysIncrementButton.addEventListener('click', () => adjustSignalPart('days', 1));
    els.signalDaysDecrementButton.addEventListener('click', () => adjustSignalPart('days', -1));
    els.signalHoursIncrementButton.addEventListener('click', () => adjustSignalPart('hours', 1));
    els.signalHoursDecrementButton.addEventListener('click', () => adjustSignalPart('hours', -1));
    els.signalStartButton?.addEventListener('click', startCardTimerFromPanel);
    els.signalStopButton?.addEventListener('click', stopCardTimerFromPanel);
    [els.signalDays, els.signalHours].forEach((input) => {
      input.addEventListener('input', renderSignalPreview);
      input.addEventListener('input', scheduleCardSaveDirtyStateSync);
      input.addEventListener('change', renderSignalPreview);
      input.addEventListener('change', scheduleCardSaveDirtyStateSync);
    });
    els.tagAddButton.addEventListener('click', addDraftTag);
    els.tagInput.addEventListener('keydown', handleTagInputKeydown);
    els.cardDescriptionEditor.addEventListener('beforeinput', handleDescriptionBeforeInput);
    els.cardDescriptionEditor.addEventListener('input', handleCardDescriptionInput);
    els.cardDescriptionEditor.addEventListener('keydown', handleDescriptionKeyboardShortcut);
    els.cardDescriptionEditor.addEventListener('keydown', handleDescriptionLink);
    els.cardDescriptionEditor.addEventListener('paste', handleDescriptionPaste);
    els.cardDescriptionEditor.addEventListener('focusout', handleDescriptionFocusOut);
    els.cardDescriptionEditor.addEventListener('click', handleDescriptionLink);
    els.cardDescriptionToolbar.addEventListener('mousedown', handleDescriptionToolbarMouseDown);
    els.cardDescriptionToolbar.addEventListener('click', handleDescriptionFormatClick);
    els.cardModal.addEventListener('input', scheduleCardSaveDirtyStateSync);
    els.cardModal.addEventListener('change', scheduleCardSaveDirtyStateSync);
    els.cardModal.addEventListener('click', (event) => {
      if (event.target.closest('[data-remove-tag], [data-suggest-tag], [data-tag-color-choice], .signal-stepper__button')) {
        scheduleCardSaveDirtyStateSync();
      }
    });
    els.repairOrderAddWorkRowButton.addEventListener('click', (event) => {
      addRepairOrderRowFromButton('works', event).catch((error) => setStatus(error.message, true));
    });
    els.repairOrderAddMaterialRowButton.addEventListener('click', (event) => {
      addRepairOrderRowFromButton('materials', event).catch((error) => setStatus(error.message, true));
    });
    els.repairOrderModal.addEventListener('input', handleRepairOrderModalInput);
    els.repairOrderModal.addEventListener('change', handleRepairOrderModalInput);
    els.repairOrderMaterialsBody?.addEventListener('click', rememberRepairOrderInventoryRow);
    els.repairOrderMaterialsBody?.addEventListener('focusin', rememberRepairOrderInventoryRow);
    els.repairOrderInventoryToggleButton?.addEventListener('click', toggleRepairOrderInventoryPanel);
    els.repairOrderInventorySearchInput?.addEventListener('input', handleRepairOrderInventorySearchInput);
    els.repairOrderInventoryQuantityInput?.addEventListener('input', renderRepairOrderInventoryPanel);
    els.repairOrderInventoryResults?.addEventListener('click', handleRepairOrderInventoryResultsClick);
    els.repairOrderInventoryFillButton?.addEventListener('click', fillRepairOrderInventoryRow);
    els.repairOrderInventoryIssueButton?.addEventListener('click', writeOffInventoryItem);
    els.repairOrderInventoryReturnButton?.addEventListener('click', returnInventoryMovement);
    els.repairOrderWorkSalaryPopover?.addEventListener('input', syncRepairOrderWorkSalaryPopoverPreview);
    els.repairOrderWorkSalaryPopover?.addEventListener('change', syncRepairOrderWorkSalaryPopoverPreview);
    els.repairOrderTagAddButton.addEventListener('click', addRepairOrderTag);
    els.repairOrderTagInput.addEventListener('keydown', handleRepairOrderTagInputKeydown);
    els.repairOrderCloseButton.addEventListener('click', toggleRepairOrderStatus);
    els.repairOrderSaveButton.addEventListener('click', saveRepairOrderDraft);
    els.repairOrderPaymentsButton.addEventListener('click', openRepairOrderPaymentsModal);
    els.repairOrderPrintButton.addEventListener('click', printRepairOrderDraft);
    els.saveCardButton.addEventListener('click', saveCard);
    els.saveStickyButton.addEventListener('click', saveSticky);
    els.archiveAction.addEventListener('click', archiveActiveCard);
    els.restoreAction.addEventListener('click', restoreActiveCard);
    els.uploadButton.addEventListener('click', uploadFiles);
    bindFilePicker(els.fileInput, captureCardEditingContext, uploadProvidedFiles);
    els.fileDropzone.addEventListener('click', openFilePickerFromDropzone);
    els.fileDropzone.addEventListener('keydown', handleFileDropzoneKeydown);
    els.fileDropzone.addEventListener('beforeinput', handleFileDropzoneBeforeInput);
    els.fileDropzone.addEventListener('input', handleFileDropzoneInput);
    els.fileDropzone.addEventListener('dragenter', handleFileDropzoneDragEnter);
    els.fileDropzone.addEventListener('dragover', handleFileDropzoneDragOver);
    els.fileDropzone.addEventListener('dragleave', handleFileDropzoneDragLeave);
    els.fileDropzone.addEventListener('drop', handleFileDropzoneDrop);
    els.fileDropzone.addEventListener('paste', handleFileDropzonePaste);
    document.addEventListener('keydown', handleFilePreviewKeydown);
    document.addEventListener('error', handleAttachmentThumbnailError, true);
    els.repairOrdersList.addEventListener('click', handleRepairOrdersListClick);
    els.repairOrdersList.addEventListener('keydown', handleRepairOrdersListKeydown);
    const CARD_VEHICLE_FIELD_LABEL = 'Марка / модель';
    const CARD_TITLE_FIELD_LABEL = 'Краткая суть';
    const CARD_TITLE_REQUIRED_MESSAGE = 'УКАЖИ КРАТКУЮ СУТЬ КАРТОЧКИ.';

    function configureCardFieldSemantics() {
      const vehicleLabel = document.querySelector('label[for="cardVehicle"]');
      if (vehicleLabel) vehicleLabel.textContent = 'МАРКА / МОДЕЛЬ';
      if (els.cardVehicle) {
        els.cardVehicle.placeholder = 'Nissan Teana J32';
        els.cardVehicle.title = 'Указывай только марку и модель автомобиля.';
      }
      const titleLabel = document.querySelector('label[for="cardTitle"]');
      if (titleLabel) titleLabel.textContent = 'КРАТКАЯ СУТЬ';
      if (els.cardTitle) {
        els.cardTitle.placeholder = 'Краткая суть проблемы, задачи или результата';
        els.cardTitle.title = 'Указывай только краткую суть карточки, без марки и модели.';
      }
    }

    function buildCardHeadingHtml(card) {
      const vehicle = String(card?.vehicle || '').trim();
      const title = String(card?.title || '').trim();
      if (vehicle && title) {
        return '<div class="card__heading"><div class="card__vehicle">' + escapeHtml(vehicle) + '</div><div class="card__title">' + escapeHtml(title) + '</div></div>';
      }
      if (vehicle) return '<div class="card__vehicle">' + escapeHtml(vehicle) + '</div>';
      return '<div class="card__title">' + escapeHtml(title) + '</div>';
    }

    function boardCardDescription(card) {
      return stripDescriptionFormatting(card?.board_summary || card?.description_preview || card?.description || 'Описание не указано');
    }

    function cardUnreadBadgeHtml(card) {
      if (card?.is_unread) {
        return '<div class="card__unread-badge" title="Не прочитано" aria-label="Не прочитано">NEW</div>';
      }
      if (card?.has_unseen_update) {
        return '<div class="card__updated-badge" title="Обновлено" aria-label="Обновлено">ОБНОВЛЕНО</div>';
      }
      return '';
    }

    function renderBoardCardHtml(card) {
      const { virtual = false } = arguments[1] || {};
      const allTags = normalizeDraftTags(card.tag_items || card.tags || []);
      const extraFilter = virtual ? extraBoardColumnPreferences().filter : null;
      const matchingTagIndex = extraFilter
        ? allTags.findIndex((tag) => tag.label === extraFilter.tag_label && tag.color === extraFilter.tag_color)
        : -1;
      const normalizedTags = matchingTagIndex > 0
        ? [allTags[matchingTagIndex], ...allTags.filter((_, index) => index !== matchingTagIndex)]
        : allTags;
      const previewTags = normalizedTags.slice(0, CARD_TAG_LIMIT);
      const extraTags = normalizedTags.length - previewTags.length;
      const tagsHtml = previewTags.length
        ? previewTags.map((tag) => '<span class="tag" data-tag-color="' + escapeHtml(tag.color) + '"><span class="tag__dot"></span>' + escapeHtml(tag.label) + '</span>').join('') + (extraTags > 0 ? '<span class="tag">+' + extraTags + '</span>' : '')
        : '';
      const headingHtml = buildCardHeadingHtml(card);
      const badgeHtml = cardUnreadBadgeHtml(card);
      const timerRunning = cardTimerIsRunning(card);
      const indicator = timerRunning ? card.indicator : 'inactive';
      const status = timerRunning ? card.status : 'inactive';
      const heatStyle = timerRunning
        ? '--deadline-heat-border:' + escapeHtml(card.deadline_heat_border_color || 'rgba(83, 191, 122, 0.34)') + ';--deadline-heat-ring:' + escapeHtml(card.deadline_heat_ring_color || 'rgba(83, 191, 122, 0.08)') + ';--deadline-heat-glow:' + escapeHtml(card.deadline_heat_glow_color || 'rgba(83, 191, 122, 0.04)') + ';'
        : '--deadline-heat-border:rgba(78, 73, 61, 0.28);--deadline-heat-ring:rgba(0, 0, 0, 0);--deadline-heat-glow:rgba(0, 0, 0, 0);';
      const timerTitle = timerRunning ? ('Таймер: ' + timerRemainingText(timerRemainingSeconds(card))) : 'Таймер не включён';
      const virtualClass = virtual ? ' card--virtual' : '';
      const virtualAttributes = virtual ? ' data-virtual-card="true"' : '';
      return '<article class="card' + virtualClass + '" style="' + heatStyle + '" draggable="' + (virtual ? 'false' : 'true') + '"' + virtualAttributes + ' data-card-id="' + escapeHtml(card.id) + '" data-timer-state="' + (timerRunning ? 'running' : 'inactive') + '" data-indicator="' + escapeHtml(indicator) + '" data-status="' + escapeHtml(status) + '" data-blink="' + (timerRunning && card.is_blinking ? "true" : "false") + '" data-unread="' + (card.is_unread ? 'true' : 'false') + '" data-updated-unseen="' + (card.has_unseen_update ? 'true' : 'false') + '" data-deadline-bucket="' + escapeHtml(timerRunning ? (card.deadline_progress_bucket ?? 0) : 0) + '" data-deadline-step="' + escapeHtml(timerRunning ? (card.deadline_progress_step_percent ?? 0) : 0) + '">' + badgeHtml + headingHtml + '<div class="card__desc">' + escapeHtml(boardCardDescription(card)) + '</div><div class="card__footer"><div class="card__signal"><span class="lamp" data-indicator="' + escapeHtml(indicator) + '" title="' + escapeHtml(timerTitle) + '" aria-label="' + escapeHtml(timerTitle) + '"></span></div><div class="card__tags">' + tagsHtml + '</div></div></article>';
    }

    function refreshVehiclePanel() {
      const profile = cloneVehicleProfile(state.vehicleProfileDraft || emptyVehicleProfile());
      const tentative = vehicleTentativeSummary(profile);
      els.vehiclePanelSummary.textContent = tentative;
      els.vehiclePanelSummary.style.display = tentative ? '' : 'none';

      const vinInput = getVehicleFieldInput('vin');
      if (vinInput) vinInput.classList.toggle('vehicle-suspect', vinLooksSuspicious(profile.vin));

    }

    async function saveCard() {
      if (state.cardSaveInFlight) return state.cardSavePromise || false;
      if (state.cardFormStale) return setStatus(els.cardSaveConflict.textContent, true);
      if (state.cardFilesMutationRequest) return setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ФАЙЛАМИ.', true);
      if (state.cardClientMutationRequest || state.cardTimerRequest || state.repairOrderMutationRequest) {
        return setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С КАРТОЧКОЙ.', true);
      }
      if (state.editingId && !state.activeCardIsFull) return setStatus('ДОЖДИТЕСЬ ЗАГРУЗКИ КАРТОЧКИ.', true);
      if (!cardVehicleNumbersCanSave() || !cardVehicleTextCanSave()) return;
      const payload = currentCardPayload();
      if (!payload.title) return setStatus(CARD_TITLE_REQUIRED_MESSAGE, true);
      if (!cardDescriptionCanSave(payload.description)) return;
      if (!cardMileageCanSave(payload.vehicle_profile)) return;
      const request = {};
      const generation = state.viewerStateGeneration;
      const session = state.operatorSessionToken;
      const editingContext = captureCardSaveWorkspace();
      state.cardSaveRequest = request;
      const owns = () => state.cardSaveRequest === request && state.viewerStateGeneration === generation
        && state.operatorSessionToken === session;
      const isCurrent = () => owns() && editingContext();
      clearCardOpenSideEffectTimer();
      const deferredSeenCardId = cancelDeferredCardSeen(state.editingId) ? state.editingId : '';
      state.cardSaveInFlight = true;
      els.cardSaveConflict?.classList.add('hidden');
      if (els.saveCardButton) els.saveCardButton.disabled = true;
      setCardSaveInteractionLocked(true);
      syncCardFilesMutationState();
      syncCardSaveDirtyState();
      let saveSucceeded = false;
      let saveChanged = false;
      const savePromise = perfMeasureAsync('saveCard', async () => {
        try {
          const data = await persistCardPayload(payload);
          if (!isCurrent() || !data) return false;
          const savedCard = data?.card || null;
          saveChanged = data?.meta?.changed === true && !savedCard?.is_unread && !savedCard?.has_unseen_update;
          saveSucceeded = true;
          setStatus('КАРТОЧКА СОХРАНЕНА.', false);
          return true;
        } catch (error) {
          if (isCurrent()) setStatus(error.message, true);
          return false;
        } finally {
          if (owns()) {
            const current = isCurrent();
            const shouldCloseAfterSave = current && saveSucceeded && els.cardModal?.classList.contains('is-open');
            state.cardSaveInFlight = false;
            state.cardSavePromise = null;
            setCardSaveInteractionLocked(false);
            syncCardFilesMutationState();
            syncCardSaveDirtyState();
            if (shouldCloseAfterSave) closeCardModal();
            if (current && deferredSeenCardId && (!saveSucceeded || !saveChanged)) {
              deferCardSeen(deferredSeenCardId, { force: true, expectedUpdatedAt: payload.expected_updated_at });
            }
          }
        }
      });
      state.cardSavePromise = savePromise;
      return savePromise;
    }

    configureCardFieldSemantics();
    consumeUrlAccessToken();
    configureOperatorIdentityUi();
    bindClientsUiEvents();
    renderVehicleProfileFields();
    applyVehicleProfileToForm(emptyVehicleProfile());
    refreshRepairOrderEntry(null);
    renderCashboxDetail();
    bindDirectCardModalCloseButtons();
    bindMobileShellEvents();
    mountStatusLine();
    applyMobileLiteMode(detectMobileLiteMode());
    renderMobileShell();
    window.addEventListener('resize', syncMobileLiteMode);
    bootstrapOperatorSession();
    refreshSnapshot(true);
    document.addEventListener('visibilitychange', handleSnapshotVisibilityChange);
    startSnapshotPolling();
    startCardTimerVisualTicker();
  </script>
</body>
</html>

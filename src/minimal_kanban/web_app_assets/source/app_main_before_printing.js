
  <script>
    const OPERATOR_SESSION_STORAGE_KEY = 'kanban-operator-session';
    const API_TOKEN_STORAGE_KEY = 'kanban-api-token';
    const BOARD_SCALE_STORAGE_KEY_PREFIX = 'kanban-board-scale:';
    const ARCHIVE_PREVIEW_LIMIT = 30;
    const CLIENTS_INITIAL_LIMIT = 35;
    const CLIENTS_SEARCH_LIMIT = 50;
    const CARD_CLIENT_SUGGESTION_LIMIT = 6;
    const BOARD_SEARCH_LIMIT = 16;
    const BOARD_SEARCH_DEBOUNCE_MS = 90;
    const CASH_JOURNAL_RENDER_BATCH_SIZE = 250;
    const CASHBOX_TRANSACTION_PAGE_SIZE = 100;
    const MOBILE_CASHBOX_TRANSACTION_LIMIT = 5;
    const REPAIR_ORDER_CONFLICT_MESSAGE = 'Карточка изменилась. Правки не сохранены. Скопируйте их и откройте наряд заново.';
    const CASHBOX_EXPENSE_NOTE_MIN_LENGTH = 10;
    const CASHBOX_CANCEL_REASON_MIN_LENGTH = 10;

    function cashboxExpenseNoteIsValid(note) {
      return String(note || '').trim().length >= CASHBOX_EXPENSE_NOTE_MIN_LENGTH;
    }
    const BOARD_SEARCH_CACHE_TTL_MS = 20000;
    const PERF_STORAGE_KEY = 'autostop-perf';
    const CARD_JOURNAL_INITIAL_LIMIT = 50;
    const CARD_JOURNAL_LIMIT_STEP = 50;
    const CARD_JOURNAL_MAX_LIMIT = 1000;
    const FULL_CARD_CACHE_LIMIT = 100;
    const CARD_OPEN_SIDE_EFFECT_DELAY_MS = 700;
    const CARD_SEEN_SUPPRESSION_TTL_MS = 60000;
    const MOBILE_VIEW_ORDER = ['board', 'cashboxes', 'inventory', 'repair-orders', 'more'];
    const MOBILE_CARD_TABS = ['overview', 'vehicle', 'files', 'journal'];
    const MOBILE_REPAIR_ORDER_TABS = ['client', 'works', 'materials', 'payments', 'totals'];
    const MOBILE_CARD_TITLE_REQUIRED_MESSAGE = 'УКАЖИ КРАТКУЮ СУТЬ КАРТОЧКИ.';
    const EXTRA_BOARD_COLUMN_DEFAULT_TAG_LABEL = 'НАДО ЧТО ТО СДЕЛАТЬ';
    const EXTRA_BOARD_COLUMN_DEFAULT_TAG_COLOR = 'red';
    const PARTS_STORE_COLUMN_ID = 'parts_store';
    const DISPLAY_DASHBOARD_MAX_IMAGES = 8;
    const SALARY_BALANCE_RESET_PERMISSION = 'salary_balance_reset';
    const EMPLOYEES_CASHBOXES_ACCESS_PERMISSION = 'employees_cashboxes_access';
    const EMPLOYEES_READ_ACCESS_PERMISSION = 'employees_read_access';

    const state = {
      actor: '',
      operatorSessionToken: localStorage.getItem(OPERATOR_SESSION_STORAGE_KEY) || '',
      operatorProfile: null,
      operatorProfileRequest: null,
      operatorProfileDenials: new Set(),
      operatorProfileRefreshAttemptAt: 0,
      operatorLoginRequest: null,
      operatorAdminRequestSeq: 0,
      operatorEmployeeBindingIntentGeneration: 0,
      operatorEmployeeBindingMutationRequest: null,
      operatorUserEditorIntentGeneration: 0,
      operatorUserSaveRequest: null,
      employeesCashboxesAccess: false,
      employeesReadAccess: false,
      employeesCashboxesAccessRevision: 0,
      personalBoardPreferences: null,
      personalBoardPreferencesRevision: 0,
      extraBoardColumnSettingsOpen: false,
      extraBoardColumnSaving: false,
      extraBoardColumnDrag: {
        active: false,
        pointerId: null,
        startClientX: 0,
        startClientY: 0,
        startX: 0,
        startY: 0,
        moved: false,
      },
      displayDashboardMessage: null,
      displayDashboardMessageSaving: false,
      displayDashboardOpenRequest: null,
      displayDashboardSaveRequest: null,
      displayDashboardContextGeneration: 0,
      displayDashboardExistingImageIds: [],
      displayDashboardExistingImageUrls: new Map(),
      displayDashboardPendingImages: [],
      displayDashboardSelectionRange: null,
      operatorUsers: [],
      operatorPermissionEditorUsername: '',
      operatorEmployeeBindingUser: '',
      apiToken: localStorage.getItem(API_TOKEN_STORAGE_KEY) || '',
      boardScale: 1,
      boardPan: {
        active: false,
        pointerId: null,
        startX: 0,
        startY: 0,
        scrollLeft: 0,
        scrollTop: 0,
        moved: false,
      },
      boardViewportPrimed: false,
      mobileLite: false,
      mobileView: 'board',
      mobileSwipe: {
        active: false,
        startX: 0,
        startY: 0,
      },
      mobileExpandedColumns: new Set(),
      mobileCardContextGeneration: 0,
      mobileCardOpenRequest: null,
      mobileCardSaveRequest: null,
      mobileCardCreateAttempt: null,
      mobileCardFilesRequest: null,
      mobileCardJournalRequest: null,
      mobileCardId: '',
      mobileCard: null,
      mobileCardDraftBaseline: '',
      mobileCardTab: 'overview',
      mobileCardCreating: false,
      mobileCardLoading: false,
      mobileCardSaving: false,
      mobileCardFilesBusy: false,
      mobileCardWriteVerificationPending: new Set(),
      mobileCardJournalPayload: null,
      mobileCardJournalLoadedFor: '',
      mobileCardJournalLimit: CARD_JOURNAL_INITIAL_LIMIT,
      mobileCardJournalLoading: false,
      mobileCashboxAction: '',
      mobileInventorySearchTimer: null,
      mobileRepairOrderContextGeneration: 0,
      mobileRepairOrderOpenRequest: null,
      mobileRepairOrderSaveRequest: null,
      mobileRepairOrderConflictMessage: '',
      mobileRepairOrderCardId: '',
      mobileRepairOrderDraftBaseline: '',
      mobileRepairOrderCard: null,
      mobileRepairOrderTab: 'client',
      mobileRepairOrderLoading: false,
      mobileRepairOrderSaving: false,
      mobileMoreLoaded: false,
      mobileMoreLoading: false,
      mobileMoreRequest: null,
      mobileMoreError: '',
      mobileMorePanel: '',
      mobileMorePanelIntent: null,
      mobileClientsLoading: false,
      mobileClientProfileLoading: false,
      mobileClientsSearchTimer: null,
      mobileEmployeesLoading: false,
      mobileArchiveLoading: false,
      mobileArchiveRestoreRequest: null,
      mobileArchiveSearchTimer: null,
      mobileSharedFilesLoading: false,
      mobileSharedFilesRequest: null,
      mobileSharedFileRenamingId: '',
      stickyDraft: null,
      stickyMutationRequest: null,
      stickyEditorGeneration: 0,
      stickyDrag: {
        active: false,
        pointerId: null,
        stickyId: null,
        startX: 0,
        startY: 0,
        startClientX: 0,
        startClientY: 0,
        moved: false,
      },
      snapshot: null,
      archiveCards: [],
      archiveQuery: '',
      archiveLoaded: false,
      archiveLoading: null,
      archiveMutationRequest: null,
      lastSnapshotRevision: '',
      gptWall: null,
      gptWallView: 'board_content',
      gptWallRequestSeq: 0,
      activeCard: null,
      activeCardIsFull: false,
      editingId: null,
      cardCreateColumnId: '',
      cardSaveInFlight: false,
      cardPersistCheckpoint: null,
      cardSaveControls: null,
      cardSavePromise: null,
      cardFilesMutationRequest: null,
      cardFileUploadCheckpoint: null,
      cardTimerState: 'inactive',
      cardTimerSaving: false,
      cardTimerTickHandle: null,
      cardInitialPayloadKey: '',
      cardFormStale: false,
      cardDescriptionLoading: false,
      cardOpeningShell: null,
      cardHydrationSeq: 0,
      fullCardCache: new Map(),
      cardFetchInFlight: new Map(),
      cardJournalLoadedFor: '',
      cardJournalRequest: null,
      cardJournalLimit: CARD_JOURNAL_INITIAL_LIMIT,
      cardFilesRenderedFor: '',
      cardOpenSideEffectTimer: null,
      cardOpenSideEffectCardId: '',
      currentTab: 'overview',
      vehicleProfileDraft: null,
      vehicleSelectedNameBaseline: null,
      draftTags: [],
      draftTagColor: 'green',
      pollHandle: null,
      cashboxNotificationPollHandle: null,
      snapshotPollGeneration: 0,
      refreshInFlight: null,
      snapshotRevisionRequest: null,
      snapshotWatchSupported: null,
      snapshotPollDueAt: 0,
      boardMoveQueue: null,
      boardMoveRequest: null,
      boardMutationGeneration: 0,
      viewerStateGeneration: 0,
      boardDragCardId: '',
      boardDragColumnId: '',
      boardDropColumnId: '',
      boardDropBeforeCardId: '',
      boardDropBeforeColumnId: '',
      unreadHoverTimers: new Map(),
      unreadSeenInFlight: new Set(),
      unreadSeenDeferredTimers: new Map(),
      cardSeenSuppressions: new Map(),
      repairOrdersFilter: 'open',
      repairOrdersQuery: '',
      repairOrdersRemoteQuery: '',
      repairOrdersSearchField: 'summary',
      repairOrdersSearchLoading: false,
      repairOrdersSortBy: 'number',
      repairOrdersSortDir: 'desc',
      repairOrdersLoadTimer: null,
      repairOrdersRequestSeq: 0,
      repairOrdersItems: [],
      repairOrdersMetaState: null,
      repairOrdersLoadError: false,
      repairOrderParentLayer: '',
      repairOrderSaveInFlight: false,
      repairOrderSavePromise: null,
      repairOrderMutationRequest: null,
      repairOrderOpenRequest: null,
      repairOrderPaymentCashboxesRequest: null,
      repairOrderLoading: false,
      repairOrderWriteReady: false,
      repairOrderConflictMessage: '',
      repairOrderInitialPayloadKey: '',
      repairOrderWorkSalaryRow: null,
      modalStack: [],
      boardSearch: {
        query: '',
        results: [],
        meta: null,
        loading: false,
        error: '',
        timer: null,
        requestSeq: 0,
        activeIndex: -1,
        open: false,
        completedQuery: '',
        completedResults: [],
        completedMeta: null,
        completedAt: 0,
        controller: null,
      },
      clients: [],
      clientsLoaded: false,
      clientsLoadError: false,
      clientsQuery: '',
      clientsActiveId: '',
      clientsActiveProfile: null,
      clientsDesktopProfile: null,
      clientsUiBound: false,
      clientsSearchTimer: null,
      clientsRequestSeq: 0,
      clientsProfileRequestSeq: 0,
      clientsProfileSelectionRequest: null,
      clientsMetaState: null,
      clientsConfirmedListMeta: null,
      clientsDraftBaseline: '',
      clientsDraftRevision: null,
      clientVehicleEditor: null,
      clientMutationRequest: null,
      clientMutationControls: null,
      clientProfileSaveCheckpoint: null,
      clientProfileUncertainEffects: new Map(),
      clientVehicleMutationCheckpoint: null,
      clientCandidateVehicleEffects: new Map(),
      sharedFiles: [],
      sharedFilesActiveId: '',
      sharedFilesStorage: null,
      sharedFilesClipboardId: '',
      sharedFilesContextPoint: null,
      sharedFilesDrag: null,
      sharedFilesRequestSeq: 0,
      sharedFilesMutationRequest: null,
      clientSuggestTimer: null,
      clientSuggestionGeneration: 0,
      clientSuggestionSignature: null,
      clientSuggestionRequests: new Map(),
      clientSuggestions: [],
      clientSuggestionProfiles: {},
      cashboxes: [],
      cashboxesLoaded: false,
      cashboxesReferencesOnly: false,
      activeCashboxId: '',
      activeCashbox: null,
      cashboxesLoadController: null,
      cashboxesRequestSeq: 0,
      cashboxNotification: null,
      cashboxNotificationRevision: 0,
      cashboxNotificationForOpen: null,
      cashboxNotificationRefreshPromise: null,
      cashboxNotificationSeenPromise: null,
      cashboxNotificationHighlights: new Map(),
      cashboxNotificationHighlightTimers: new Map(),
      cashboxJournalData: null,
      cashboxJournalView: 'journal',
      cashboxJournalFilters: { query: '', cashbox: '', type: 'all', period: 'all', periodKind: '', periodKey: '', periodLabel: '' },
      cashboxJournalVisibleRowLimit: CASH_JOURNAL_RENDER_BATCH_SIZE,
      cashboxDragId: '',
      cashboxDropBeforeId: '',
      cashboxDragIgnoreClicksUntil: 0,
      cashboxCancelTransactionId: '',
      cashboxTransferDraft: {
        sourceId: '',
        targetId: '',
        amount: '',
        note: '',
      },
      inventoryItems: [],
      inventoryLoaded: false,
      inventoryQuery: '',
      inventoryActiveId: '',
      inventoryView: 'positions',
      inventoryStockFilter: 'all',
      inventoryMovements: [],
      inventoryMovementsLoaded: false,
      inventoryMovementsLoading: false,
      inventorySearchTimer: null,
      inventorySaving: false,
      repairOrderInventoryOpen: false,
      repairOrderInventoryQuery: '',
      repairOrderInventorySelectedId: '',
      repairOrderInventoryRowIndex: '',
      employees: [],
      employeesLoadedMonth: '',
      employeesReferencePromise: null,
      employeeNames: null,
      employeeNamesLoadedMonth: '',
      employeeNamesPromise: null,
      employeesWorkspaceLoadGeneration: 0,
      activeEmployeeId: '',
      employeeCreateMode: false,
      employeesReportDetailsOpen: false,
      employeeFormBaseline: null,
      employeeFormRevision: null,
      payrollMonth: '',
      payrollReport: null,
      payrollReportMonth: '',
      activeEmployeeSalaryId: '',
      activeEmployeeSalaryReconciliationReportId: '',
      employeeSalarySheet: null,
      employeeSalaryReconciliationPeriodMode: 'days',
      employeeSalaryReconciliationDays: '30',
      employeeSalaryReconciliationDateFrom: null,
      employeeSalaryReconciliationDateTo: null,
      employeeSalaryActionKind: '',
      employeeSalaryActionDraft: '',
      employeeSalaryAdvanceOpen: false,
      employeeSalaryAdvanceDraft: '',
      employeeSalaryAdvanceNoteDraft: '',
      employeeSalaryCashboxId: '',
      employeeSalaryResetPending: false,
      employeeSalaryResetIntent: null,
      employeeMoneyMutationOperation: null,
      employeeEditOperation: null,
      employeeShiftAccrualOpen: false,
      employeeShiftAccrualDraft: '',
      employeesUiBound: false,
      operatorAdminPermissionUiBound: false,
      repairOrderPaymentsUiBound: false,
      repairOrderTags: [],
      repairOrderPayments: [],
      repairOrderPaymentVerificationPending: '',
      repairOrderWriteVerificationPending: '',
      repairOrderTagColor: 'green',
      aiCompactContextCache: { signature: '', packet: null },
      agentTaskId: '',
      agentSyncedTaskId: '',
      cardCleanupPollTimer: null,
      cardCleanupState: 'idle',
      cardCleanupError: '',
      cardEnrichmentRequest: null,
      agentTaskContext: null,
      cardClientMutationRequest: null,
      cardTimerRequest: null,
      pendingCardClientId: '',
      pendingCardClientVersion: '',
      clientSuggestionFocusIndex: -1,
      clientSuggestionQuery: '',
      pendingCardClientVehicleId: '',
      pendingCreateClientVehicleFromCard: false,
      cardClientCreateSaving: false,
      cardClientCreateGeneration: 0,
      cardClientCreateCheckpoint: null,
      cardClientCreateControls: null,
      filePreview: {
        attachmentId: '',
        fileName: '',
        objectUrl: '',
        loading: false,
        error: '',
      },
    };

    function buildBoardModuleSharedContext(name) {
      if (name === 'cashbox_ops') return {
        abortCashboxesLoad,
        beginCashboxMoneyRequest,
        CASHBOX_CANCEL_REASON_MIN_LENGTH,
        cashboxBalanceDisplay,
        cashboxBalanceMinor,
        cashboxBalanceSign,
        cashboxExpenseNoteIsValid,
        cashboxNotificationViewerGuard,
        cashboxViewHasPage,
        currentCashboxSummary,
        operatorCanAccessEmployeesCashboxes,
        parsePaymentAmount,
        showCashboxPage,
        cashboxFormatMinorAmount,
        cashboxTransactionById,
        cashboxTransactionCanBeCancelled,
        escapeHtml,
        loadMoreCashboxTransactions,
        maybeOpenModal,
        popModal,
        refreshCashboxesAfterMoneyMutation,
        renderMobileCashboxes,
        requireEmployeesCashboxesAccess,
      };
      if (name !== 'auxiliary') return {};
      return {
        ATTACHMENT_MIME_TO_EXTENSION,
        DISPLAY_DASHBOARD_MAX_IMAGES,
        SHARED_FILE_UPLOAD_MAX_SIZE_BYTES,
        applyArchivedCardPatch,
        applyStickySnapshot,
        archivedCardsTotal,
        arrayBufferToBase64,
        attachmentExtension,
        attachmentMimeTypeFromExtension,
        captureViewerRequestContext,
        cardFilesApi,
        cardHeading,
        clipboardAttachmentName,
        columnLabelById,
        downloadAttachment,
        escapeHtml,
        filteredArchiveCards,
        fetchAttachmentBlob,
        filesFromTransfer,
        finiteNonNegativeNumber,
        finiteNumber,
        formatBytes,
        formatDate,
        isModalOpen,
        loadArchive,
        maybeOpenModal,
        normalizeAttachmentMimeType,
        openMobileCardDetail,
        popModal,
        pushModal,
        refreshSnapshot,
        renderMobileMore,
        renderMobileMoreModules,
        requireOperatorSession,
        setMobileView,
        stripDescriptionFormatting,
        syncMobileMorePanelChrome,
        withAccessToken,
      };
    }

    const SNAPSHOT_POLL_INTERVAL_MS = 8000;
    const SNAPSHOT_WATCH_DELAY_MS = 500;
    const SNAPSHOT_POLL_MODAL_INTERVAL_MS = 15000;
    const API_READ_RETRY_LIMIT = 1;
    const API_READ_RETRY_BASE_DELAY_MS = 150;
    const API_READ_TIMEOUT_MS = 10000;
    const API_PERF_READ_TIMEOUT_MS = 6000;
    const CASHBOX_NOTIFICATION_ACK_TIMEOUT_MS = 10000;
    const CARD_UNREAD_HOVER_DELAY_MS = 260;
    const CARD_UPDATED_HOVER_DELAY_MS = 80;

    const COLUMN_TONES = [
      { tint: 'rgba(38, 47, 41, 0.95)', head: 'rgba(95, 109, 86, 0.22)', edge: '#70796c', empty: 'rgba(167, 178, 132, 0.06)' },
      { tint: 'rgba(35, 41, 45, 0.95)', head: 'rgba(108, 116, 132, 0.18)', edge: '#6f7880', empty: 'rgba(147, 161, 176, 0.06)' },
      { tint: 'rgba(45, 43, 37, 0.95)', head: 'rgba(129, 114, 84, 0.18)', edge: '#827763', empty: 'rgba(181, 156, 107, 0.06)' },
      { tint: 'rgba(40, 44, 39, 0.95)', head: 'rgba(110, 122, 96, 0.16)', edge: '#76806f', empty: 'rgba(160, 174, 135, 0.05)' },
    ];
    const SUGGESTED_TAGS = [
      { label: 'ждет очереди', color: 'green' },
      { label: 'В работе', color: 'yellow' },
      { label: 'надо что то сделать', color: 'red' },
    ];
    const CARD_TAG_LIMIT = 3;
    const CARD_STORED_TAG_LIMIT = 4;
    const READY_CARD_TAG_LABEL = 'ГОТОВ';
    const READY_COLUMN_LABEL = 'Готовые автомобили';
    const MOBILE_LITE_BREAKPOINT = 760;
    const MOBILE_LITE_MEDIA_QUERY = '(max-width: 760px)';
    const MOBILE_LITE_USER_AGENT_RE = /Android|webOS|iPhone|iPad|iPod|Mobile|Opera Mini|IEMobile/i;
    const REPAIR_ORDER_TAG_LIMIT = 5;
    const REPAIR_ORDERS_LIST_LIMIT = 300;
    const REPAIR_ORDER_SORT_FIELDS = ['number', 'opened_at', 'closed_at'];
    const REPAIR_ORDER_SORT_DIRECTIONS = ['asc', 'desc'];
    const REPAIR_ORDER_SEARCH_FIELDS = ['number', 'date', 'client', 'phone', 'vehicle', 'summary', 'license_plate'];
    const REPAIR_ORDER_ROW_TOTAL_ROUNDING_TOLERANCE = 0.011;
    const TAG_COLOR_OPTIONS = [
      { value: 'green', label: 'Зелёная' },
      { value: 'yellow', label: 'Жёлтая' },
      { value: 'red', label: 'Красная' },
    ];
    const CLIENT_PHONE_LIMIT = 3;
    const CLIENT_EMAIL_LIMIT = 3;
    const VEHICLE_FIELD_GROUPS = [
      {
        title: 'Идентификация',
        fields: [
          { name: 'display_name', label: 'Марка / модель', wide: true },
          { name: 'registration_plate', label: 'Гос номер', mono: true, centered: true },
          { name: 'production_year', label: 'Год', type: 'number', min: '1900', max: '2100', step: '1', centered: true },
          { name: 'mileage', label: 'Пробег', type: 'number', min: '0', step: '1', centered: true },
          { name: 'vin', label: 'VIN', copy: true, mono: true, wide: true, maxlength: '17' },
        ],
      },
      {
        title: 'Агрегаты',
        fields: [
          { name: 'engine_model', label: 'Модель двигателя', wide: true },
          { name: 'gearbox_model', label: 'Модель КПП', wide: true },
          { name: 'drivetrain', label: 'Привод', wide: true },
        ],
      },
    ];
    VEHICLE_FIELD_GROUPS[0].title = '';
    VEHICLE_FIELD_GROUPS[0].fields.splice(
      4,
      0,
      { name: 'customer_phone', label: 'Телефон клиента', wide: true },
      { name: 'customer_name', label: 'ФИО клиента', wide: true },
    );
    const VEHICLE_FIELD_MAP = Object.fromEntries(
      VEHICLE_FIELD_GROUPS.flatMap((group) => group.fields.map((field) => [field.name, field]))
    );
    const VEHICLE_PRIMARY_FIELDS = VEHICLE_FIELD_GROUPS.flatMap((group) => group.fields.map((field) => field.name));
    function ensureRepairOrderPaymentsUi() {
      const footerActions = document.querySelector('#repairOrderModal .repair-order-footer__actions');
      if (footerActions && !document.getElementById('repairOrderPaymentsButton')) {
        const button = document.createElement('button');
        button.className = 'btn btn--ghost repair-order-money-button';
        button.id = 'repairOrderPaymentsButton';
        button.type = 'button';
        button.textContent = '₽';
        button.title = 'ОПЛАТЫ';
        button.setAttribute('aria-label', 'ОПЛАТЫ');
        footerActions.insertBefore(button, document.getElementById('repairOrderPrintButton'));
      }
    }

    function ensureRepairOrderPaymentsModalUi() {
      if (!document.getElementById('repairOrderPaymentsModal')) {
        document.body.insertAdjacentHTML(
          'beforeend',
          '<div class="modal" id="repairOrderPaymentsModal">'
            + '<div class="dialog dialog--repair-order-payments">'
            + '<div class="dialog__head">'
            + '<div class="dialog__title">Оплаты по заказ-наряду</div>'
            + '<button class="btn" data-close="repair-order-payments">Закрыть</button>'
            + '</div>'
            + '<div class="repair-order-payments-layout">'
            + '<div class="repair-order-payments-head"><div class="repair-order-payments-summary" id="repairOrderPaymentsMeta">Пока нет оплат.</div></div>'
            + '<div class="repair-order-payments-form">'
            + '<div class="field field--compact"><label for="repairOrderPaymentCashbox">Касса</label><select id="repairOrderPaymentCashbox"></select></div>'
            + '<div class="field field--compact"><label for="repairOrderPaymentAmount">Сумма</label><input id="repairOrderPaymentAmount" type="text" inputmode="decimal" maxlength="24"></div>'
            + '<button class="btn btn--accent" id="repairOrderPaymentAddButton" type="button" title="Добавить оплату" aria-label="Добавить оплату">+ Добавить оплату</button>'
            + '<div class="field field--compact repair-order-payments-form__note"><label for="repairOrderPaymentNote">Комментарий</label><input id="repairOrderPaymentNote" type="text" maxlength="240" placeholder="Предоплата / оплата по работам"></div>'
            + '</div>'
            + '<div class="repair-order-payments-list" id="repairOrderPaymentsList"></div>'
            + '</div>'
            + '</div>'
            + '</div>'
        );
      }
    }
    // @include employees_markup.js

    ensureRepairOrderPaymentsUi();

    const els = {
      boardScroll: document.querySelector('.board-scroll'),
      board: document.getElementById('board'),
      statusLine: document.getElementById('statusLine'),
      mobileAppShell: document.getElementById('mobileAppShell'),
      mobileShellMain: document.getElementById('mobileShellMain'),
      mobileStatusLine: document.getElementById('mobileStatusLine'),
      mobileOperatorButton: document.getElementById('mobileOperatorButton'),
      mobileCardCreateButton: document.getElementById('mobileCardCreateButton'),
      mobileBoardRefreshButton: document.getElementById('mobileBoardRefreshButton'),
      mobileBoardColumns: document.getElementById('mobileBoardColumns'),
      mobileCardDetail: document.getElementById('mobileCardDetail'),
      mobileCardTabs: document.getElementById('mobileCardTabs'),
      mobileCardBackButton: document.getElementById('mobileCardBackButton'),
      mobileCardSaveButton: document.getElementById('mobileCardSaveButton'),
      mobileCardTitleLine: document.getElementById('mobileCardTitleLine'),
      mobileCardLinkWarning: document.getElementById('mobileCardLinkWarning'),
      mobileCardTitleInput: document.getElementById('mobileCardTitleInput'),
      mobileCardVehicleInput: document.getElementById('mobileCardVehicleInput'),
      mobileCardDescriptionInput: document.getElementById('mobileCardDescriptionInput'),
      mobileCardColumnSelect: document.getElementById('mobileCardColumnSelect'),
      mobileCardDeadlineDays: document.getElementById('mobileCardDeadlineDays'),
      mobileCardDeadlineHours: document.getElementById('mobileCardDeadlineHours'),
      mobileCardDeadlinePreview: document.getElementById('mobileCardDeadlinePreview'),
      mobileCardVehicleProfile: document.getElementById('mobileCardVehicleProfile'),
      mobileCardFiles: document.getElementById('mobileCardFiles'),
      mobileCardFileInput: document.getElementById('mobileCardFileInput'),
      mobileCardFileAddButton: document.getElementById('mobileCardFileAddButton'),
      mobileCardFileMeta: document.getElementById('mobileCardFileMeta'),
      mobileCardJournal: document.getElementById('mobileCardJournal'),
      mobileCardJournalMeta: document.getElementById('mobileCardJournalMeta'),
      mobileCardJournalRefreshButton: document.getElementById('mobileCardJournalRefreshButton'),
      mobileCardRepairOrderButton: document.getElementById('mobileCardRepairOrderButton'),
      mobileCashboxRefreshButton: document.getElementById('mobileCashboxRefreshButton'),
      mobileCashboxList: document.getElementById('mobileCashboxList'),
      mobileCashboxDetail: document.getElementById('mobileCashboxDetail'),
      mobileCashboxIncomeButton: document.getElementById('mobileCashboxIncomeButton'),
      mobileCashboxExpenseButton: document.getElementById('mobileCashboxExpenseButton'),
      mobileCashboxTransferButton: document.getElementById('mobileCashboxTransferButton'),
      mobileCashboxActionPanel: document.getElementById('mobileCashboxActionPanel'),
      mobileCashboxActionTitle: document.getElementById('mobileCashboxActionTitle'),
      mobileCashboxAmountInput: document.getElementById('mobileCashboxAmountInput'),
      mobileCashboxTargetField: document.getElementById('mobileCashboxTargetField'),
      mobileCashboxTargetSelect: document.getElementById('mobileCashboxTargetSelect'),
      mobileCashboxNoteInput: document.getElementById('mobileCashboxNoteInput'),
      mobileCashboxSubmitButton: document.getElementById('mobileCashboxSubmitButton'),
      mobileCashboxActionCancelButton: document.getElementById('mobileCashboxActionCancelButton'),
      mobileInventoryNewButton: document.getElementById('mobileInventoryNewButton'),
      mobileInventoryRefreshButton: document.getElementById('mobileInventoryRefreshButton'),
      mobileInventorySearchInput: document.getElementById('mobileInventorySearchInput'),
      mobileInventoryItemsList: document.getElementById('mobileInventoryItemsList'),
      mobileInventoryNameInput: document.getElementById('mobileInventoryNameInput'),
      mobileInventoryCatalogInput: document.getElementById('mobileInventoryCatalogInput'),
      mobileInventoryUnitSelect: document.getElementById('mobileInventoryUnitSelect'),
      mobileInventoryQuantityInput: document.getElementById('mobileInventoryQuantityInput'),
      mobileInventoryReplenishQuantityInput: document.getElementById('mobileInventoryReplenishQuantityInput'),
      mobileInventoryCostPriceInput: document.getElementById('mobileInventoryCostPriceInput'),
      mobileInventorySalePriceInput: document.getElementById('mobileInventorySalePriceInput'),
      mobileInventorySaveButton: document.getElementById('mobileInventorySaveButton'),
      mobileInventoryReplenishButton: document.getElementById('mobileInventoryReplenishButton'),
      mobileInventoryStatusLine: document.getElementById('mobileInventoryStatusLine'),
      mobileInventoryRecentMovements: document.getElementById('mobileInventoryRecentMovements'),
      mobileRepairOrdersRefreshButton: document.getElementById('mobileRepairOrdersRefreshButton'),
      mobileRepairOrdersList: document.getElementById('mobileRepairOrdersList'),
      mobileRepairOrderDetail: document.getElementById('mobileRepairOrderDetail'),
      mobileRepairOrderTabs: document.getElementById('mobileRepairOrderTabs'),
      mobileRepairOrderBackButton: document.getElementById('mobileRepairOrderBackButton'),
      mobileRepairOrderSaveButton: document.getElementById('mobileRepairOrderSaveButton'),
      mobileRepairOrderNumber: document.getElementById('mobileRepairOrderNumber'),
      mobileRepairOrderStatus: document.getElementById('mobileRepairOrderStatus'),
      mobileRepairOrderSaveWarning: document.getElementById('mobileRepairOrderSaveWarning'),
      mobileRepairOrderStatusSelect: document.getElementById('mobileRepairOrderStatusSelect'),
      mobileRepairOrderWorks: document.getElementById('mobileRepairOrderWorks'),
      mobileRepairOrderMaterials: document.getElementById('mobileRepairOrderMaterials'),
      mobileRepairOrderPayments: document.getElementById('mobileRepairOrderPayments'),
      mobileRepairOrderPaymentCashbox: document.getElementById('mobileRepairOrderPaymentCashbox'),
      mobileRepairOrderPaymentAmount: document.getElementById('mobileRepairOrderPaymentAmount'),
      mobileRepairOrderPaymentNote: document.getElementById('mobileRepairOrderPaymentNote'),
      mobileRepairOrderAddPaymentButton: document.getElementById('mobileRepairOrderAddPaymentButton'),
      mobileRepairOrderTotals: document.getElementById('mobileRepairOrderTotals'),
      mobileMoreRefreshButton: document.getElementById('mobileMoreRefreshButton'),
      mobileMoreGrid: document.getElementById('mobileMoreGrid'),
      mobileClientsPanel: document.getElementById('mobileClientsPanel'),
      mobileClientsBackButton: document.getElementById('mobileClientsBackButton'),
      mobileClientsSearchInput: document.getElementById('mobileClientsSearchInput'),
      mobileClientsMeta: document.getElementById('mobileClientsMeta'),
      mobileClientsList: document.getElementById('mobileClientsList'),
      mobileClientDetail: document.getElementById('mobileClientDetail'),
      mobileEmployeesPanel: document.getElementById('mobileEmployeesPanel'),
      mobileEmployeesBackButton: document.getElementById('mobileEmployeesBackButton'),
      mobileEmployeesMeta: document.getElementById('mobileEmployeesMeta'),
      mobileEmployeesList: document.getElementById('mobileEmployeesList'),
      mobileEmployeeDetail: document.getElementById('mobileEmployeeDetail'),
      mobileArchivePanel: document.getElementById('mobileArchivePanel'),
      mobileArchiveBackButton: document.getElementById('mobileArchiveBackButton'),
      mobileArchiveSearchInput: document.getElementById('mobileArchiveSearchInput'),
      mobileArchiveMeta: document.getElementById('mobileArchiveMeta'),
      mobileArchiveList: document.getElementById('mobileArchiveList'),
      mobileSharedFilesPanel: document.getElementById('mobileSharedFilesPanel'),
      mobileSharedFilesBackButton: document.getElementById('mobileSharedFilesBackButton'),
      mobileSharedFilesUploadButton: document.getElementById('mobileSharedFilesUploadButton'),
      mobileSharedFilesInput: document.getElementById('mobileSharedFilesInput'),
      mobileSharedFilesMeta: document.getElementById('mobileSharedFilesMeta'),
      mobileSharedFilesList: document.getElementById('mobileSharedFilesList'),
      boardSettingsButton: document.getElementById('boardSettingsButton'),
      topbarStatusHost: document.getElementById('topbarStatusHost'),
      stickyDockButton: document.getElementById('stickyDockButton'),
      operatorButton: document.getElementById('operatorButton'),
      archiveButton: document.getElementById('archiveButton'),
      repairOrdersButton: document.getElementById('repairOrdersButton'),
      clientsButton: document.getElementById('clientsButton'),
      sharedFilesButton: document.getElementById('sharedFilesButton'),
      cashboxesButton: document.getElementById('cashboxesButton'),
      inventoryButton: document.getElementById('inventoryButton'),
      employeesButton: document.getElementById('employeesButton'),
      repairOrdersSearchInput: document.getElementById('repairOrdersSearchInput'),
      repairOrdersSearchSpinner: document.getElementById('repairOrdersSearchSpinner'),
      repairOrdersSortBy: document.getElementById('repairOrdersSortBy'),
      repairOrdersSortDir: document.getElementById('repairOrdersSortDir'),
      boardSearchInput: document.getElementById('boardSearchInput'),
      boardSearchClearButton: document.getElementById('boardSearchClearButton'),
      boardSearchResults: document.getElementById('boardSearchResults'),
      boardSettingsModal: document.getElementById('boardSettingsModal'),
      boardScaleInput: document.getElementById('boardScaleInput'),
      boardScaleValue: document.getElementById('boardScaleValue'),
      boardScaleReset: document.getElementById('boardScaleReset'),
      openDisplayDashboardButton: document.getElementById('openDisplayDashboardButton'),
      openModuleMapSettingsButton: document.getElementById('openModuleMapSettingsButton'),
      openManagerStructureSettingsButton: document.getElementById('openManagerStructureSettingsButton'),
      editDisplayDashboardMessageButton: document.getElementById('editDisplayDashboardMessageButton'),
      displayDashboardMessageModal: document.getElementById('displayDashboardMessageModal'),
      displayDashboardMessageMeta: document.getElementById('displayDashboardMessageMeta'),
      displayDashboardMessageToolbar: document.getElementById('displayDashboardMessageToolbar'),
      displayDashboardFontSize: document.getElementById('displayDashboardFontSize'),
      displayDashboardEmojiButton: document.getElementById('displayDashboardEmojiButton'),
      displayDashboardEmojiPalette: document.getElementById('displayDashboardEmojiPalette'),
      displayDashboardMessageEditor: document.getElementById('displayDashboardMessageEditor'),
      displayDashboardImageInput: document.getElementById('displayDashboardImageInput'),
      displayDashboardMessageImages: document.getElementById('displayDashboardMessageImages'),
      displayDashboardMessageSaveButton: document.getElementById('displayDashboardMessageSaveButton'),
      extraBoardColumnToggleButton: document.getElementById('extraBoardColumnToggleButton'),
      partsStoreColumnToggleButton: document.getElementById('partsStoreColumnToggleButton'),
      extraBoardColumnFilterButton: document.getElementById('extraBoardColumnFilterButton'),
      extraBoardColumnFilterPanel: document.getElementById('extraBoardColumnFilterPanel'),
      extraBoardColumnTagLabelInput: document.getElementById('extraBoardColumnTagLabelInput'),
      extraBoardColumnTagSuggestions: document.getElementById('extraBoardColumnTagSuggestions'),
      extraBoardColumnTagColorSelect: document.getElementById('extraBoardColumnTagColorSelect'),
      extraBoardColumnFilterSaveButton: document.getElementById('extraBoardColumnFilterSaveButton'),
      stickyModal: document.getElementById('stickyModal'),
      stickyModalTitle: document.getElementById('stickyModalTitle'),
      stickyText: document.getElementById('stickyText'),
      stickyDays: document.getElementById('stickyDays'),
      stickyHours: document.getElementById('stickyHours'),
      saveStickyButton: document.getElementById('saveStickyButton'),
      identityModal: document.getElementById('identityModal'),
      identityInput: document.getElementById('identityInput'),
      identityPassword: document.getElementById('identityPassword'),
      identityMeta: document.getElementById('identityMeta'),
      identitySave: document.getElementById('identitySave'),
      operatorProfileModal: document.getElementById('operatorProfileModal'),
      operatorProfileMeta: document.getElementById('operatorProfileMeta'),
      operatorStatsGrid: document.getElementById('operatorStatsGrid'),
      operatorActivityList: document.getElementById('operatorActivityList'),
      operatorAdminButton: document.getElementById('operatorAdminButton'),
      operatorLogoutButton: document.getElementById('operatorLogoutButton'),
      operatorAdminModal: document.getElementById('operatorAdminModal'),
      operatorAdminCloseButton: document.getElementById('operatorAdminCloseButton'),
      operatorAdminUsersPanel: document.getElementById('operatorAdminUsersPanel'),
      adminUsersList: document.getElementById('adminUsersList'),
      operatorUserEditorPanel: document.getElementById('operatorUserEditorPanel'),
      operatorUsersListPanel: document.getElementById('operatorUsersListPanel'),
      operatorUserEmployeeBindingPanel: document.getElementById('operatorUserEmployeeBindingPanel'),
      operatorUserEmployeeBindingTitle: document.getElementById('operatorUserEmployeeBindingTitle'),
      operatorUserEmployeeSelect: document.getElementById('operatorUserEmployeeSelect'),
      operatorUserEmployeeSaveButton: document.getElementById('operatorUserEmployeeSaveButton'),
      operatorUserEmployeeClearButton: document.getElementById('operatorUserEmployeeClearButton'),
      operatorUserEmployeeCancelButton: document.getElementById('operatorUserEmployeeCancelButton'),
      adminUserLogin: document.getElementById('adminUserLogin'),
      adminUserPassword: document.getElementById('adminUserPassword'),
      adminUserSalaryBalanceReset: document.getElementById('adminUserSalaryBalanceReset'),
      adminUserEmployeesCashboxesAccess: document.getElementById('adminUserEmployeesCashboxesAccess'),
      adminUserEmployeesReadAccess: document.getElementById('adminUserEmployeesReadAccess'),
      adminSaveUserButton: document.getElementById('adminSaveUserButton'),
      archiveModal: document.getElementById('archiveModal'),
      archiveList: document.getElementById('archiveList'),
      archiveSearchInput: document.getElementById('archiveSearchInput'),
      archiveSearchMeta: document.getElementById('archiveSearchMeta'),
      repairOrdersModal: document.getElementById('repairOrdersModal'),
      clientsModal: document.getElementById('clientsModal'),
      clientsMeta: document.getElementById('clientsMeta'),
      clientsSearchInput: document.getElementById('clientsSearchInput'),
      clientsList: document.getElementById('clientsList'),
      clientNewButton: document.getElementById('clientNewButton'),
      clientProfilePane: document.querySelector('.clients-profile-pane'),
      clientProfileTitle: document.getElementById('clientProfileTitle'),
      clientProfilePhone: document.getElementById('clientProfilePhone'),
      clientDebtValue: document.getElementById('clientDebtValue'),
      clientTypeInput: document.getElementById('clientTypeInput'),
      clientLastNameInput: document.getElementById('clientLastNameInput'),
      clientFirstNameInput: document.getElementById('clientFirstNameInput'),
      clientMiddleNameInput: document.getElementById('clientMiddleNameInput'),
      clientDisplayNameInput: document.getElementById('clientDisplayNameInput'),
      clientPhoneInput: document.getElementById('clientPhoneInput'),
      clientPhoneFields: document.getElementById('clientPhoneFields'),
      clientPhoneAddButton: document.getElementById('clientPhoneAddButton'),
      clientEmailInput: document.getElementById('clientEmailInput'),
      clientEmailFields: document.getElementById('clientEmailFields'),
      clientEmailAddButton: document.getElementById('clientEmailAddButton'),
      clientCommentInput: document.getElementById('clientCommentInput'),
      clientRequisitesDetails: document.getElementById('clientRequisitesDetails'),
      clientLegalNameInput: document.getElementById('clientLegalNameInput'),
      clientShortNameInput: document.getElementById('clientShortNameInput'),
      clientInnInput: document.getElementById('clientInnInput'),
      clientKppInput: document.getElementById('clientKppInput'),
      clientOgrnInput: document.getElementById('clientOgrnInput'),
      clientCheckingAccountInput: document.getElementById('clientCheckingAccountInput'),
      clientBankNameInput: document.getElementById('clientBankNameInput'),
      clientBikInput: document.getElementById('clientBikInput'),
      clientCorrespondentAccountInput: document.getElementById('clientCorrespondentAccountInput'),
      clientLegalAddressInput: document.getElementById('clientLegalAddressInput'),
      clientActualAddressInput: document.getElementById('clientActualAddressInput'),
      clientContactPersonInput: document.getElementById('clientContactPersonInput'),
      clientContactPositionInput: document.getElementById('clientContactPositionInput'),
      clientSaveButton: document.getElementById('clientSaveButton'),
      clientVehicleAddButton: document.getElementById('clientVehicleAddButton'),
      clientVehiclesList: document.getElementById('clientVehiclesList'),
      clientOrdersList: document.getElementById('clientOrdersList'),
      sharedFilesModal: document.getElementById('sharedFilesModal'),
      sharedFilesMeta: document.getElementById('sharedFilesMeta'),
      sharedFilesDesktop: document.getElementById('sharedFilesDesktop'),
      sharedFilesContextMenu: document.getElementById('sharedFilesContextMenu'),
      sharedFilesInput: document.getElementById('sharedFilesInput'),
      sharedFilesUploadButton: document.getElementById('sharedFilesUploadButton'),
      sharedFilesOpenButton: document.getElementById('sharedFilesOpenButton'),
      sharedFilesDownloadButton: document.getElementById('sharedFilesDownloadButton'),
      sharedFilesRenameButton: document.getElementById('sharedFilesRenameButton'),
      sharedFilesCopyButton: document.getElementById('sharedFilesCopyButton'),
      sharedFilesPasteButton: document.getElementById('sharedFilesPasteButton'),
      sharedFilesDeleteButton: document.getElementById('sharedFilesDeleteButton'),
      cashboxesModal: document.getElementById('cashboxesModal'),
      inventoryModal: document.getElementById('inventoryModal'),
      inventoryPositionsTab: document.getElementById('inventoryPositionsTab'),
      inventoryMovementsTab: document.getElementById('inventoryMovementsTab'),
      inventoryStockFilter: document.getElementById('inventoryStockFilter'),
      inventoryPositionsPanel: document.getElementById('inventoryPositionsPanel'),
      inventoryMovementsPanel: document.getElementById('inventoryMovementsPanel'),
      inventorySearchInput: document.getElementById('inventorySearchInput'),
      inventoryItemsList: document.getElementById('inventoryItemsList'),
      inventoryTableBody: document.getElementById('inventoryTableBody'),
      inventoryMovementsBody: document.getElementById('inventoryMovementsBody'),
      inventoryMovementsRefreshButton: document.getElementById('inventoryMovementsRefreshButton'),
      inventoryNewButton: document.getElementById('inventoryNewButton'),
      inventoryDetailTitle: document.getElementById('inventoryDetailTitle'),
      inventoryQuickState: document.getElementById('inventoryQuickState'),
      inventoryNameInput: document.getElementById('inventoryNameInput'),
      inventoryCatalogInput: document.getElementById('inventoryCatalogInput'),
      inventoryUnitSelect: document.getElementById('inventoryUnitSelect'),
      inventoryQuantityInput: document.getElementById('inventoryQuantityInput'),
      inventoryCostPriceInput: document.getElementById('inventoryCostPriceInput'),
      inventorySalePriceInput: document.getElementById('inventorySalePriceInput'),
      inventorySaveButton: document.getElementById('inventorySaveButton'),
      inventoryReplenishQuantityInput: document.getElementById('inventoryReplenishQuantityInput'),
      inventoryReplenishButton: document.getElementById('inventoryReplenishButton'),
      inventoryStatusLine: document.getElementById('inventoryStatusLine'),
      cashboxJournalModal: document.getElementById('cashboxJournalModal'),
      cashboxTransferModal: document.getElementById('cashboxTransferModal'),
      employeesModal: document.getElementById('employeesModal'),
      employeeSalaryModal: document.getElementById('employeeSalaryModal'),
      employeeSalaryReconciliationPeriodModal: document.getElementById('employeeSalaryReconciliationPeriodModal'),
      employeesList: document.getElementById('employeesList'),
      employeesCardMode: document.getElementById('employeesCardMode'),
      employeesProfilePanel: document.getElementById('employeesProfilePanel'),
      employeeProfileConflict: document.getElementById('employeeProfileConflict'),
      employeesReportPanel: document.getElementById('employeesReportPanel'),
      employeesReadOnlyNotice: document.getElementById('employeesReadOnlyNotice'),
      employeesDetailsPanel: document.getElementById('employeesDetailsPanel'),
      employeesReportShell: document.getElementById('employeesReportShell'),
      employeesMonthInput: document.getElementById('employeesMonthInput'),
      employeeSalaryReconciliationPeriodMode: document.getElementById('employeeSalaryReconciliationPeriodMode'),
      employeeSalaryReconciliationDaysInput: document.getElementById('employeeSalaryReconciliationDaysInput'),
      employeeSalaryReconciliationDaysField: document.getElementById('employeeSalaryReconciliationDaysField'),
      employeeSalaryReconciliationDateFromInput: document.getElementById('employeeSalaryReconciliationDateFromInput'),
      employeeSalaryReconciliationDateToInput: document.getElementById('employeeSalaryReconciliationDateToInput'),
      employeeSalaryReconciliationDateFromField: document.getElementById('employeeSalaryReconciliationDateFromField'),
      employeeSalaryReconciliationDateToField: document.getElementById('employeeSalaryReconciliationDateToField'),
      employeeSalaryReconciliationPeriodTitle: document.getElementById('employeeSalaryReconciliationPeriodTitle'),
      employeeSalaryReconciliationOpenButton: document.getElementById('employeeSalaryReconciliationOpenButton'),
      employeeSalaryReconciliationCancelButton: document.getElementById('employeeSalaryReconciliationCancelButton'),
      employeesMeta: document.getElementById('employeesMeta'),
      employeesReportMeta: document.getElementById('employeesReportMeta'),
      employeesDetailsMeta: document.getElementById('employeesDetailsMeta'),
      employeesDetailTable: document.getElementById('employeesDetailTable'),
      employeesCreateButton: document.getElementById('employeesCreateButton'),
      employeeNameInput: document.getElementById('employeeNameInput'),
      employeeMiddleNameInput: document.getElementById('employeeMiddleNameInput'),
      employeePositionInput: document.getElementById('employeePositionInput'),
      employeeSalaryModeInput: document.getElementById('employeeSalaryModeInput'),
      employeeBaseSalaryInput: document.getElementById('employeeBaseSalaryInput'),
      employeeWorkPercentInput: document.getElementById('employeeWorkPercentInput'),
      employeeMaterialPercentInput: document.getElementById('employeeMaterialPercentInput'),
      employeeRepairOrderPercentInput: document.getElementById('employeeRepairOrderPercentInput'),
      employeeIncentivesList: document.getElementById('employeeIncentivesList'),
      employeeIncentiveAddChoices: document.getElementById('employeeIncentiveAddChoices'),
      employeeShiftAccrualButton: document.getElementById('employeeShiftAccrualButton'),
      employeeShiftAccrualDialog: document.getElementById('employeeShiftAccrualDialog'),
      employeeShiftAccrualAmountInput: document.getElementById('employeeShiftAccrualAmountInput'),
      employeeShiftAccrualConfirmButton: document.getElementById('employeeShiftAccrualConfirmButton'),
      employeeShiftAccrualCancelButton: document.getElementById('employeeShiftAccrualCancelButton'),
      employeeActiveInput: document.getElementById('employeeActiveInput'),
      employeeSaveButton: document.getElementById('employeeSaveButton'),
      employeeDeleteButton: document.getElementById('employeeDeleteButton'),
      employeeSalaryTitle: document.getElementById('employeeSalaryTitle'),
      employeeSalaryBalance: document.getElementById('employeeSalaryBalance'),
      employeeSalarySummary: document.getElementById('employeeSalarySummary'),
      employeeSalaryJournalMeta: document.getElementById('employeeSalaryJournalMeta'),
      employeeSalaryJournalTable: document.getElementById('employeeSalaryJournalTable'),
      employeeSalaryResetButton: document.getElementById('employeeSalaryResetButton'),
      employeeSalaryPayoutButton: document.getElementById('employeeSalaryPayoutButton'),
      employeeSalaryAdvanceButton: document.getElementById('employeeSalaryAdvanceButton'),
      employeeSalaryActionDialog: document.getElementById('employeeSalaryActionDialog'),
      employeeSalaryActionTitle: document.getElementById('employeeSalaryActionTitle'),
      employeeSalaryAmountInput: document.getElementById('employeeSalaryAmountInput'),
      employeeSalaryCashboxSelect: document.getElementById('employeeSalaryCashboxSelect'),
      employeeSalaryActionConfirmButton: document.getElementById('employeeSalaryActionConfirmButton'),
      employeeSalaryActionCancelButton: document.getElementById('employeeSalaryActionCancelButton'),
      employeeSalaryAdvanceDialog: document.getElementById('employeeSalaryAdvanceDialog'),
      employeeSalaryAdvanceTitle: document.getElementById('employeeSalaryAdvanceTitle'),
      employeeSalaryAdvanceAmountInput: document.getElementById('employeeSalaryAdvanceAmountInput'),
      employeeSalaryAdvanceCashboxSelect: document.getElementById('employeeSalaryAdvanceCashboxSelect'),
      employeeSalaryAdvanceCommentInput: document.getElementById('employeeSalaryAdvanceCommentInput'),
      employeeSalaryAdvanceConfirmButton: document.getElementById('employeeSalaryAdvanceConfirmButton'),
      employeeSalaryAdvanceCancelButton: document.getElementById('employeeSalaryAdvanceCancelButton'),
      cashboxesList: document.getElementById('cashboxesList'),
      cashboxJournalButton: document.getElementById('cashboxJournalButton'),
      cashboxJournalLedgerButton: document.getElementById('cashboxJournalLedgerButton'),
      cashboxJournalStatsButton: document.getElementById('cashboxJournalStatsButton'),
      cashboxJournalDownloadButton: document.getElementById('cashboxJournalDownloadButton'),
      cashboxDetailTitle: document.getElementById('cashboxDetailTitle'),
      cashboxDetailMeta: document.getElementById('cashboxDetailMeta'),
      cashboxAmountInput: document.getElementById('cashboxAmountInput'),
      cashboxNoteInput: document.getElementById('cashboxNoteInput'),
      cashboxIncomeButton: document.getElementById('cashboxIncomeButton'),
      cashboxTransferButton: document.getElementById('cashboxTransferButton'),
      cashboxExpenseButton: document.getElementById('cashboxExpenseButton'),
      cashboxTransactions: document.getElementById('cashboxTransactions'),
      cashboxCancelPopover: document.getElementById('cashboxCancelPopover'),
      cashboxCancelMeta: document.getElementById('cashboxCancelMeta'),
      cashboxCancelReasonInput: document.getElementById('cashboxCancelReasonInput'),
      cashboxCancelFeedback: document.getElementById('cashboxCancelFeedback'),
      cashboxCancelDismissButton: document.getElementById('cashboxCancelDismissButton'),
      cashboxCancelConfirmButton: document.getElementById('cashboxCancelConfirmButton'),
      cashboxJournalText: document.getElementById('cashboxJournalText'),
      cashboxTransferSourceName: document.getElementById('cashboxTransferSourceName'),
      cashboxTransferSourceBalance: document.getElementById('cashboxTransferSourceBalance'),
      cashboxTransferTargets: document.getElementById('cashboxTransferTargets'),
      cashboxTransferAmountInput: document.getElementById('cashboxTransferAmountInput'),
      cashboxTransferNoteInput: document.getElementById('cashboxTransferNoteInput'),
      cashboxTransferPreview: document.getElementById('cashboxTransferPreview'),
      cashboxTransferConfirmButton: document.getElementById('cashboxTransferConfirmButton'),
      repairOrdersOpenTab: document.getElementById('repairOrdersOpenTab'),
      repairOrdersReadyTab: document.getElementById('repairOrdersReadyTab'),
      repairOrdersClosedTab: document.getElementById('repairOrdersClosedTab'),
      repairOrdersMeta: document.getElementById('repairOrdersMeta'),
      repairOrdersTableHead: document.getElementById('repairOrdersTableHead'),
      repairOrdersList: document.getElementById('repairOrdersList'),
      gptWallModal: document.getElementById('gptWallModal'),
      gptWallMeta: document.getElementById('gptWallMeta'),
      gptWallText: document.getElementById('gptWallText'),
      gptWallBoardTab: document.getElementById('gptWallBoardTab'),
      gptWallEventsTab: document.getElementById('gptWallEventsTab'),
      gptWallRefresh: document.getElementById('gptWallRefresh'),
      cardModal: document.getElementById('cardModal'),
      cardModalTitle: document.getElementById('cardModalTitle'),
      cardModalCloseButtonTop: document.getElementById('cardModalCloseButtonTop'),
      cardModalCloseButtonBottom: document.getElementById('cardModalCloseButtonBottom'),
      cardVehicle: document.getElementById('cardVehicle'),
      cardTitle: document.getElementById('cardTitle'),
      cardDescription: document.getElementById('cardDescription'),
      cardDescriptionEditor: document.getElementById('cardDescriptionEditor'),
      cardDescriptionToolbar: document.getElementById('cardDescriptionToolbar'),
      signalPreview: document.getElementById('signalPreview'),
      signalState: document.getElementById('signalState'),
      signalActions: document.getElementById('signalActions'),
      signalStartButton: document.getElementById('signalStartButton'),
      signalStopButton: document.getElementById('signalStopButton'),
      signalDays: document.getElementById('signalDays'),
      signalHours: document.getElementById('signalHours'),
      signalDaysValue: document.getElementById('signalDaysValue'),
      signalHoursValue: document.getElementById('signalHoursValue'),
      signalDaysIncrementButton: document.getElementById('signalDaysIncrementButton'),
      signalDaysDecrementButton: document.getElementById('signalDaysDecrementButton'),
      signalHoursIncrementButton: document.getElementById('signalHoursIncrementButton'),
      signalHoursDecrementButton: document.getElementById('signalHoursDecrementButton'),
      vehiclePanelSummary: document.getElementById('vehiclePanelSummary'),
      vehicleProfileFields: document.getElementById('vehicleProfileFields'),
      clientMatchPanel: document.getElementById('clientMatchPanel'),
      cardLinkWarning: document.getElementById('cardLinkWarning'),
      clientMatchList: document.getElementById('clientMatchList'),
      cardClientCreateModal: document.getElementById('cardClientCreateModal'),
      cardClientCreateTypeInput: document.getElementById('cardClientCreateTypeInput'),
      cardClientCreateNameInput: document.getElementById('cardClientCreateNameInput'),
      cardClientCreatePhoneFields: document.getElementById('cardClientCreatePhoneFields'),
      cardClientCreateCommentInput: document.getElementById('cardClientCreateCommentInput'),
      cardClientCreateVehicleInput: document.getElementById('cardClientCreateVehicleInput'),
      cardClientCreateVehicleSummary: document.getElementById('cardClientCreateVehicleSummary'),
      cardClientCreateSaveButton: document.getElementById('cardClientCreateSaveButton'),
      repairOrderButton: document.getElementById('repairOrderButton'),
      repairOrderModal: document.getElementById('repairOrderModal'),
      repairOrderModalTitle: document.getElementById('repairOrderModalTitle'),
      repairOrderNumber: document.getElementById('repairOrderNumber'),
      repairOrderDate: document.getElementById('repairOrderDate'),
      repairOrderOpenedAt: document.getElementById('repairOrderOpenedAt'),
      repairOrderClosedAt: document.getElementById('repairOrderClosedAt'),
      repairOrderStatus: document.getElementById('repairOrderStatus'),
      repairOrderClient: document.getElementById('repairOrderClient'),
      repairOrderPhone: document.getElementById('repairOrderPhone'),
      repairOrderVehicle: document.getElementById('repairOrderVehicle'),
      repairOrderLicensePlate: document.getElementById('repairOrderLicensePlate'),
      repairOrderVin: document.getElementById('repairOrderVin'),
      repairOrderMileage: document.getElementById('repairOrderMileage'),
      repairOrderPaymentMethod: document.getElementById('repairOrderPaymentMethod'),
      repairOrderPrepayment: document.getElementById('repairOrderPrepayment'),
      repairOrderPaymentsButton: document.getElementById('repairOrderPaymentsButton'),
      repairOrderPaymentsModal: document.getElementById('repairOrderPaymentsModal'),
      repairOrderPaymentsMeta: document.getElementById('repairOrderPaymentsMeta'),
      repairOrderPaymentsList: document.getElementById('repairOrderPaymentsList'),
      repairOrderPaymentCashbox: document.getElementById('repairOrderPaymentCashbox'),
      repairOrderPaymentAmount: document.getElementById('repairOrderPaymentAmount'),
      repairOrderPaymentNote: document.getElementById('repairOrderPaymentNote'),
      repairOrderPaymentAddButton: document.getElementById('repairOrderPaymentAddButton'),
      repairOrderReason: document.getElementById('repairOrderReason'),
      repairOrderComment: document.getElementById('repairOrderComment'),
      repairOrderNote: document.getElementById('repairOrderNote'),
      repairOrderTagMeta: document.getElementById('repairOrderTagMeta'),
      repairOrderTagColorPicker: document.getElementById('repairOrderTagColorPicker'),
      repairOrderTagList: document.getElementById('repairOrderTagList'),
      repairOrderTagInput: document.getElementById('repairOrderTagInput'),
      repairOrderTagAddButton: document.getElementById('repairOrderTagAddButton'),
      repairOrderWorksBody: document.getElementById('repairOrderWorksBody'),
      repairOrderMaterialsBody: document.getElementById('repairOrderMaterialsBody'),
      repairOrderWorkSalaryPopover: document.getElementById('repairOrderWorkSalaryPopover'),
      repairOrderWorkSalaryTitle: document.getElementById('repairOrderWorkSalaryTitle'),
      repairOrderWorkSalaryMeta: document.getElementById('repairOrderWorkSalaryMeta'),
      repairOrderWorkSalaryGuarantee: document.getElementById('repairOrderWorkSalaryGuarantee'),
      repairOrderWorkSalaryPercent: document.getElementById('repairOrderWorkSalaryPercent'),
      repairOrderWorkSalaryCostPrice: document.getElementById('repairOrderWorkSalaryCostPrice'),
      repairOrderWorkSalaryTotal: document.getElementById('repairOrderWorkSalaryTotal'),
      repairOrderWorkSalaryCostPreview: document.getElementById('repairOrderWorkSalaryCostPreview'),
      repairOrderWorkSalaryServicePercent: document.getElementById('repairOrderWorkSalaryServicePercent'),
      repairOrderWorkSalaryAmount: document.getElementById('repairOrderWorkSalaryAmount'),
      repairOrderAddWorkRowButton: document.getElementById('repairOrderAddWorkRowButton'),
      repairOrderAddMaterialRowButton: document.getElementById('repairOrderAddMaterialRowButton'),
      repairOrderInventoryToggleButton: document.getElementById('repairOrderInventoryToggleButton'),
      repairOrderInventoryPanel: document.getElementById('repairOrderInventoryPanel'),
      repairOrderInventorySearchInput: document.getElementById('repairOrderInventorySearchInput'),
      repairOrderInventoryResults: document.getElementById('repairOrderInventoryResults'),
      repairOrderInventorySelected: document.getElementById('repairOrderInventorySelected'),
      repairOrderInventoryStock: document.getElementById('repairOrderInventoryStock'),
      repairOrderInventoryQuantityInput: document.getElementById('repairOrderInventoryQuantityInput'),
      repairOrderInventoryFillButton: document.getElementById('repairOrderInventoryFillButton'),
      repairOrderInventoryIssueButton: document.getElementById('repairOrderInventoryIssueButton'),
      repairOrderInventoryReturnButton: document.getElementById('repairOrderInventoryReturnButton'),
      repairOrderInventoryStatus: document.getElementById('repairOrderInventoryStatus'),
      repairOrderCloseButton: document.getElementById('repairOrderCloseButton'),
      repairOrderSaveButton: document.getElementById('repairOrderSaveButton'),
      repairOrderSaveWarning: document.getElementById('repairOrderSaveWarning'),
      repairOrderPrintButton: document.getElementById('repairOrderPrintButton'),
      tagList: document.getElementById('tagList'),
      tagMeta: document.getElementById('tagMeta'),
      tagSuggestions: document.getElementById('tagSuggestions'),
      tagColorPicker: document.getElementById('tagColorPicker'),
      tagInput: document.getElementById('tagInput'),
      tagAddButton: document.getElementById('tagAddButton'),
      saveCardButton: document.getElementById('saveCardButton'),
      cardSaveConflict: document.getElementById('cardSaveConflict'),
      archiveAction: document.getElementById('archiveAction'),
      restoreAction: document.getElementById('restoreAction'),
      cardAgentButton: document.getElementById('cardAgentButton'),
      fileDropzone: document.getElementById('fileDropzone'),
      fileDropMeta: document.getElementById('fileDropMeta'),
      fileInput: document.getElementById('fileInput'),
      uploadButton: document.getElementById('uploadButton'),
      fileList: document.getElementById('fileList'),
      filePreviewPanel: document.getElementById('filePreviewPanel'),
      filePreviewTitle: document.getElementById('filePreviewTitle'),
      filePreviewMeta: document.getElementById('filePreviewMeta'),
      filePreviewStatus: document.getElementById('filePreviewStatus'),
      filePreviewImage: document.getElementById('filePreviewImage'),
      logList: document.getElementById('logList'),
    };

    const escapeHtml = (value) => String(value ?? '').replace(/[&<>"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[char]));

    function delay(ms) {
      return new Promise((resolve) => window.setTimeout(resolve, ms));
    }

    function perfEnabled() {
      try {
        return localStorage.getItem(PERF_STORAGE_KEY) === '1';
      } catch (_) {
        return false;
      }
    }

    function apiReadTimeoutMs() {
      return perfEnabled() ? API_PERF_READ_TIMEOUT_MS : API_READ_TIMEOUT_MS;
    }

    function perfNow() {
      return window.performance?.now ? window.performance.now() : Date.now();
    }

    function perfStart(name) {
      if (!perfEnabled()) return null;
      const token = {
        name,
        startedAt: perfNow(),
        startMark: name + ':start:' + Date.now() + ':' + Math.random().toString(16).slice(2),
      };
      try {
        window.performance?.mark?.(token.startMark);
      } catch (_) {
      }
      return token;
    }

    function perfEnd(token, detail = {}) {
      if (!token) return;
      const endedAt = perfNow();
      const durationMs = Math.max(0, endedAt - token.startedAt);
      const entry = { name: token.name, duration_ms: Math.round(durationMs * 10) / 10, detail, at: new Date().toISOString() };
      window.__AUTOSTOP_PERF__ = Array.isArray(window.__AUTOSTOP_PERF__) ? window.__AUTOSTOP_PERF__ : [];
      window.__AUTOSTOP_PERF__.push(entry);
      if (window.__AUTOSTOP_PERF__.length > 250) window.__AUTOSTOP_PERF__.shift();
      try {
        const endMark = token.startMark + ':end';
        window.performance?.mark?.(endMark);
        window.performance?.measure?.(token.name, token.startMark, endMark);
      } catch (_) {
      }
      if (window.console?.debug) window.console.debug('[autostop-perf]', entry);
    }

    async function perfMeasureAsync(name, callback) {
      const token = perfStart(name);
      try {
        return await callback();
      } finally {
        perfEnd(token);
      }
    }

    function stripDescriptionFormatting(value) {
      let text = String(value || '');
      for (let index = 0; index < 4; index += 1) {
        const previous = text;
        text = text
          .replace(/\+\+([\s\S]+?)\+\+/g, '$1')
          .replace(/\*\*([\s\S]+?)\*\*/g, '$1')
          .replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, '$1$2');
        if (text === previous) break;
      }
      return text;
    }

    const DESCRIPTION_MAX_LENGTH = 20000;
    const DESCRIPTION_BLOCK_TAGS = new Set(['DIV', 'P', 'LI']);

    function descriptionLinkTarget(text) {
      const value = String(text || '');
      if (!/^(?:https?:\/\/|www\.)[^\s<>"`«»“”]+$/i.test(value)) return '';
      const target = /^www\./i.test(value) ? 'https://' + value : value;
      try {
        const url = new URL(target);
        return (url.protocol === 'http:' || url.protocol === 'https:') && url.hostname ? target : '';
      } catch (_) {
        return '';
      }
    }

    function descriptionLinkEnd(candidate, formatting) {
      let end = candidate.length;
      const open = new Set(formatting);
      const balance = { ')': 0, ']': 0, '}': 0 };
      const pairs = { '(': ')', '[': ']', '{': '}' };
      for (const char of candidate) {
        if (char in pairs) balance[pairs[char]] -= 1;
        else if (char in balance) balance[char] += 1;
      }
      while (end > 0) {
        const last = candidate[end - 1];
        const marker = ['**', '++', '*'].find((item) => open.has(item) && candidate.endsWith(item, end));
        if (/[.,!?;:'»”’]/.test(last)) {
          end -= 1;
        } else if (balance[last] > 0) {
          balance[last] -= 1;
          end -= 1;
        } else if (marker) {
          end -= marker.length;
          open.delete(marker);
        } else {
          break;
        }
      }
      return end;
    }

    function descriptionLinks(value) {
      const text = String(value || '');
      const links = [];
      const formatting = new Set();
      let position = 0;
      for (const match of text.matchAll(/\b(?:https?:\/\/|www\.)[^\s<>"`«»“”]+/gi)) {
        for (const marker of text.slice(position, match.index).match(/\*\*|\+\+|\*|[\r\n]/g) || []) {
          if (/[\r\n]/.test(marker)) formatting.delete('*');
          else if (formatting.has(marker)) formatting.delete(marker);
          else formatting.add(marker);
        }
        const end = descriptionLinkEnd(match[0], formatting);
        const label = match[0].slice(0, end);
        const target = descriptionLinkTarget(label);
        if (target) links.push({ start: match.index, end: match.index + end, label, target });
        position = match.index + (target ? end : 0);
      }
      return links;
    }

    function descriptionLinkHtml(link) {
      return '<a data-description-link href="' + escapeHtml(link.target)
        + '" target="_blank" rel="noopener noreferrer" tabindex="0">' + escapeHtml(link.label) + '</a>';
    }

    function descriptionTextToHtml(value, format = false) {
      const text = String(value || '');
      const links = descriptionLinks(text);
      // Protect URLs from formatting; escape literal markers for a lossless round trip.
      const literal = (part) => part.replace(/\uE000/g, '\uE000e');
      let protectedText = '';
      let position = 0;
      links.forEach((link, index) => {
        protectedText += literal(text.slice(position, link.start)) + '\uE000' + index + '\uE001';
        position = link.end;
      });
      protectedText += literal(text.slice(position));
      let html = escapeHtml(protectedText);
      if (format) html = html
        .replace(/\+\+([\s\S]+?)\+\+/g, '<u>$1</u>')
        .replace(/\*\*([\s\S]+?)\*\*/g, '<strong>$1</strong>')
        .replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>');
      html = html.replace(/\r\n|\r|\n/g, '<br>');
      return html.replace(/\uE000(?:(\d+)\uE001|e)/g,
        (_, index) => index === undefined ? '\uE000' : descriptionLinkHtml(links[Number(index)]));
    }

    function descriptionMarkdownToHtml(value) {
      return descriptionTextToHtml(value, true);
    }

    function descriptionAnchorTarget(anchor, contexts = new Map()) {
      if (!anchor.textContent || anchor.querySelector('br, div, p, li')) return '';
      const parent = anchor.parentNode;
      if (!contexts.has(parent)) {
        let source = '';
        const positions = new Map();
        for (const node of parent.childNodes) {
          const start = source.length;
          source += descriptionNodeToMarkdown(node);
          if (node.nodeName === 'A') positions.set(node, { start, end: source.length });
        }
        contexts.set(parent, { positions, links: descriptionLinks(source) });
      }
      const { positions, links } = contexts.get(parent);
      const range = positions.get(anchor);
      const link = links.find((item) => item.start <= range.start && item.end >= range.end);
      return link?.target || '';
    }

    function syncDescriptionLinkTargets() {
      const contexts = new Map();
      els.cardDescriptionEditor?.querySelectorAll('a[data-description-link]').forEach((anchor) => {
        const target = descriptionAnchorTarget(anchor, contexts);
        if (target) anchor.setAttribute('href', target);
        else anchor.removeAttribute('href');
        anchor.tabIndex = target ? 0 : -1;
      });
    }

    function handleDescriptionFocusOut(event) {
      const editor = els.cardDescriptionEditor;
      if (!editor || (event.relatedTarget && editor.contains(event.relatedTarget))) return;
      let unpacked = false;
      const contexts = new Map();
      editor.querySelectorAll('a[data-description-link]').forEach((anchor) => {
        const target = descriptionAnchorTarget(anchor, contexts);
        if (!target || target !== descriptionLinkTarget(anchor.textContent)) {
          anchor.replaceWith(...anchor.childNodes);
          unpacked = true;
        }
      });
      if (unpacked) editor.normalize();
      const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT);
      const nodes = [];
      while (walker.nextNode()) {
        const node = walker.currentNode;
        if (!node.parentElement?.closest('a') && descriptionLinks(node.nodeValue).length) nodes.push(node);
      }
      nodes.forEach((node) => {
        const { fragment, marker } = descriptionPlainTextFragment(node.nodeValue);
        marker.remove();
        node.replaceWith(fragment);
      });
      syncDescriptionLinkTargets();
    }

    function handleDescriptionLink(event) {
      if (event.type === 'keydown' && event.key !== 'Enter') return;
      const anchor = event.target.closest?.('a[data-description-link]');
      if (!anchor || !els.cardDescriptionEditor?.contains(anchor)) return;
      const target = descriptionAnchorTarget(anchor);
      if (!target) return;
      event.preventDefault();
      const selection = window.getSelection();
      if (event.type === 'click' && event.detail && selection && !selection.isCollapsed) return;
      anchor.setAttribute('href', target);
      window.open(target, '_blank', 'noopener,noreferrer');
    }

    function descriptionFormatTagName(kind) {
      if (kind === 'bold') return 'strong';
      if (kind === 'italic') return 'em';
      if (kind === 'underline') return 'u';
      return null;
    }

    function descriptionElementHasStyle(element, kind) {
      const tag = element.tagName || '';
      const style = element.style || {};
      if (kind === 'bold') {
        const rawWeight = String(style.fontWeight || '').trim();
        return tag === 'B' || tag === 'STRONG' || rawWeight === 'bold' || finiteNumber(rawWeight) >= 600;
      }
      if (kind === 'italic') return tag === 'I' || tag === 'EM' || String(style.fontStyle || '').trim() === 'italic';
      if (kind === 'underline') return tag === 'U' || String(style.textDecorationLine || style.textDecoration || '').includes('underline');
      return false;
    }

    function wrapDescriptionMarkdown(text, kind) {
      if (!text) return '';
      if (kind === 'bold') return '**' + text + '**';
      if (kind === 'italic') return '*' + text + '*';
      if (kind === 'underline') return '++' + text + '++';
      return text;
    }

    function descriptionNodeToMarkdown(node, activeFormats = new Set()) {
      if (!node) return '';
      if (node.nodeType === Node.TEXT_NODE) return String(node.nodeValue || '');
      if (node.nodeType !== Node.ELEMENT_NODE) return '';
      const element = node;
      const tag = element.tagName || '';
      if (tag === 'BR') return '\n';
      if (tag === 'A' && element.hasAttribute('data-description-link') && !element.querySelector('br, div, p, li')) {
        return element.textContent || '';
      }
      const formats = ['bold', 'italic', 'underline'].filter((kind) =>
        !activeFormats.has(kind) && descriptionElementHasStyle(element, kind));
      const nextFormats = new Set([...activeFormats, ...formats]);
      let text = Array.from(element.childNodes || []).map((child) => descriptionNodeToMarkdown(child, nextFormats)).join('');
      formats.forEach((kind) => { text = wrapDescriptionMarkdown(text, kind); });
      if (tag === 'LI') text = '- ' + text;
      if (DESCRIPTION_BLOCK_TAGS.has(tag)) text += '\n';
      return text;
    }

    function descriptionEditorToMarkdown(editor) {
      if (!editor) return '';
      return Array.from(editor.childNodes || [])
        .map((node) => descriptionNodeToMarkdown(node))
        .join('')
        .replace(/\u00a0/g, ' ')
        .replace(/\n{3,}/g, '\n\n');
    }

    function syncCardDescriptionSourceFromEditor() {
      if (!els.cardDescription || !els.cardDescriptionEditor) return;
      const baseline = state.cardDescriptionBaseline;
      const value = baseline && baseline.html === els.cardDescriptionEditor.innerHTML
        ? baseline.raw : descriptionEditorToMarkdown(els.cardDescriptionEditor);
      els.cardDescription.value = value;
      return value;
    }

    function setCardDescriptionValue(value) {
      const nextValue = String(value || '');
      state.cardDescriptionBaseline = null;
      if (els.cardDescription) els.cardDescription.value = nextValue;
      state.cardDescriptionLoading = false;
      if (els.cardDescriptionEditor) {
        els.cardDescriptionEditor.innerHTML = descriptionMarkdownToHtml(nextValue);
        if (typeof value === 'string') {
          state.cardDescriptionBaseline = { raw: value, html: els.cardDescriptionEditor.innerHTML };
        }
        els.cardDescriptionEditor.contentEditable = 'true';
        els.cardDescriptionEditor.classList.remove('is-loading');
        els.cardDescriptionEditor.removeAttribute('aria-busy');
      }
      els.cardDescriptionToolbar?.querySelectorAll('[data-description-format]').forEach((button) => {
        button.disabled = false;
      });
      if (els.saveCardButton && !state.cardSaveInFlight && !state.cardFilesMutationRequest) els.saveCardButton.disabled = false;
      syncCardDescriptionHeight();
    }

    function getCardDescriptionValue() {
      return syncCardDescriptionSourceFromEditor() ?? String(els.cardDescription?.value || '');
    }

    function normalizedSingleLineText(value) {
      // Match Python str.split() after the form's existing JavaScript trim.
      return String(value ?? '').trim()
        .replace(/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/g, ' ')
        .replace(/^ | $/g, '');
    }

    function cardTextCanSave(payload, mobile = false) {
      const fields = [
        [payload.title, 120, 'ЗАГОЛОВОК', mobile ? els.mobileCardTitleInput : els.cardTitle],
        [normalizedSingleLineText(payload.vehicle), 60, 'МАРКА / МОДЕЛЬ', mobile ? els.mobileCardVehicleInput : els.cardVehicle],
        [payload.description, DESCRIPTION_MAX_LENGTH, 'ОПИСАНИЕ КАРТОЧКИ', mobile ? els.mobileCardDescriptionInput : els.cardDescriptionEditor],
      ];
      for (const [text, limit, label, field] of fields) {
        // UTF-16 length is only a bound. The server counts Unicode code points.
        if (!text || text.length <= limit || (text.length <= 2 * limit && Array.from(text).length <= limit)) continue;
        if (mobile) setMobileCardTab('overview');
        setStatus('В ПОЛЕ «' + label + '» МОЖНО ВВЕСТИ ДО ' + limit + ' СИМВОЛОВ.', true);
        field?.focus();
        return false;
      }
      return true;
    }

    function handleCardDescriptionInput() {
      if (state.cardDescriptionLoading) return;
      syncDescriptionLinkTargets();
      syncCardDescriptionSourceFromEditor();
      syncCardDescriptionHeight();
      scheduleCardSaveDirtyStateSync();
    }

    function descriptionSelectionRange() {
      const editor = els.cardDescriptionEditor;
      const selection = window.getSelection();
      if (!editor || !selection || !selection.rangeCount) return null;
      const range = selection.getRangeAt(0);
      if (!editor.contains(range.commonAncestorContainer) && range.commonAncestorContainer !== editor) return null;
      return range;
    }

    function descriptionSelectionCoversEditor() {
      const editor = els.cardDescriptionEditor;
      const range = descriptionSelectionRange();
      if (!editor || !range) return false;
      const fullRange = document.createRange();
      fullRange.selectNodeContents(editor);
      return range.compareBoundaryPoints(Range.START_TO_START, fullRange) <= 0
        && range.compareBoundaryPoints(Range.END_TO_END, fullRange) >= 0;
    }

    function descriptionPlainTextFragment(value, linkify = true) {
      const template = document.createElement('template');
      template.innerHTML = linkify ? descriptionTextToHtml(value)
        : escapeHtml(String(value || '')).replace(/\r\n|\r|\n/g, '<br>');
      const fragment = template.content;
      const marker = document.createTextNode('');
      fragment.appendChild(marker);
      return { fragment, marker };
    }

    function insertDescriptionPlainText(value) {
      const editor = els.cardDescriptionEditor;
      if (!editor) return;
      editor.focus();
      let range = descriptionSelectionRange();
      if (!range) {
        range = document.createRange();
        range.selectNodeContents(editor);
        range.collapse(false);
      }
      const start = range.startContainer;
      const anchor = (start.nodeType === Node.ELEMENT_NODE ? start : start.parentElement)?.closest('a[data-description-link]');
      if (anchor && !range.collapsed && anchor.contains(range.endContainer) && range.toString() === anchor.textContent) {
        range.selectNode(anchor);
      }
      range.deleteContents();
      const parent = range.startContainer.nodeType === Node.ELEMENT_NODE
        ? range.startContainer : range.startContainer.parentElement;
      const { fragment, marker } = descriptionPlainTextFragment(value, !parent?.closest('a[data-description-link]'));
      range.insertNode(fragment);
      const selection = window.getSelection();
      const nextRange = document.createRange();
      nextRange.setStartBefore(marker);
      nextRange.collapse(true);
      marker.remove();
      selection.removeAllRanges();
      selection.addRange(nextRange);
      handleCardDescriptionInput();
    }

    function handleDescriptionBeforeInput(event) {
      if (event.inputType !== 'insertText' || typeof event.data !== 'string') return;
      if (!descriptionSelectionCoversEditor()) return;
      event.preventDefault();
      insertDescriptionPlainText(event.data);
    }

    function handleDescriptionPaste(event) {
      const text = String(event.clipboardData?.getData('text/plain') || '');
      event.preventDefault();
      if (text) insertDescriptionPlainText(text);
    }

    function applyDescriptionFormat(kind) {
      const editor = els.cardDescriptionEditor;
      const tagName = descriptionFormatTagName(kind);
      if (!editor || !tagName) return;
      editor.focus();
      const range = descriptionSelectionRange();
      if (!range) return;
      // Format whole links so Markdown markers cannot become part of a saved URL.
      for (const edge of ['start', 'end']) {
        const node = range[edge + 'Container'];
        const parent = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
        const anchor = parent?.closest('a[data-description-link]');
        if (anchor && editor.contains(anchor)) {
          if (edge === 'start') range.setStartBefore(anchor);
          else range.setEndAfter(anchor);
        }
      }
      const wrapper = document.createElement(tagName);
      if (range.collapsed) {
        wrapper.appendChild(document.createTextNode(''));
        range.insertNode(wrapper);
      } else {
        wrapper.appendChild(range.extractContents());
        range.insertNode(wrapper);
      }
      const selection = window.getSelection();
      const nextRange = document.createRange();
      nextRange.selectNodeContents(wrapper);
      if (range.collapsed) nextRange.collapse(false);
      selection.removeAllRanges();
      selection.addRange(nextRange);
      handleCardDescriptionInput();
    }

    function handleDescriptionToolbarMouseDown(event) {
      if (event.target.closest('[data-description-format]')) event.preventDefault();
    }

    function handleDescriptionFormatClick(event) {
      const button = event.target.closest('[data-description-format]');
      if (!button) return;
      event.preventDefault();
      applyDescriptionFormat(button.dataset.descriptionFormat);
    }

    function handleDescriptionKeyboardShortcut(event) {
      if (!event.ctrlKey || event.altKey || event.metaKey) return;
      const key = String(event.key || '').toLowerCase();
      const format = { b: 'bold', i: 'italic', u: 'underline' }[key];
      if (!format) return;
      event.preventDefault();
      applyDescriptionFormat(format);
    }

    function hydrateEmployeesUiRefs() {
      for (const id of [
        'employeesModal', 'employeeSalaryModal', 'employeeSalaryReconciliationPeriodModal',
        'employeesList', 'employeesCardMode', 'employeesProfilePanel', 'employeeProfileConflict',
        'employeesReportPanel', 'employeesReadOnlyNotice', 'employeesDetailsPanel',
        'employeesReportShell', 'employeesMonthInput', 'employeeSalaryReconciliationPeriodMode',
        'employeeSalaryReconciliationDaysInput', 'employeeSalaryReconciliationDaysField', 'employeeSalaryReconciliationDateFromInput',
        'employeeSalaryReconciliationDateToInput', 'employeeSalaryReconciliationDateFromField', 'employeeSalaryReconciliationDateToField',
        'employeeSalaryReconciliationPeriodTitle', 'employeeSalaryReconciliationOpenButton', 'employeeSalaryReconciliationCancelButton',
        'employeesMeta', 'employeesReportMeta', 'employeesDetailsMeta',
        'employeesDetailTable', 'employeesCreateButton', 'employeeNameInput',
        'employeeMiddleNameInput', 'employeePositionInput', 'employeeSalaryModeInput',
        'employeeBaseSalaryInput', 'employeeWorkPercentInput', 'employeeMaterialPercentInput',
        'employeeRepairOrderPercentInput', 'employeeIncentivesList', 'employeeIncentiveAddChoices',
        'employeeShiftAccrualButton', 'employeeShiftAccrualDialog', 'employeeShiftAccrualAmountInput',
        'employeeShiftAccrualConfirmButton', 'employeeShiftAccrualCancelButton', 'employeeActiveInput',
        'employeeSaveButton', 'employeeDeleteButton', 'employeeSalaryTitle',
        'employeeSalaryBalance', 'employeeSalarySummary', 'employeeSalaryJournalMeta',
        'employeeSalaryJournalTable', 'employeeSalaryResetButton', 'employeeSalaryPayoutButton',
        'employeeSalaryAdvanceButton', 'employeeSalaryActionDialog', 'employeeSalaryActionTitle',
        'employeeSalaryAmountInput', 'employeeSalaryCashboxSelect', 'employeeSalaryActionConfirmButton',
        'employeeSalaryActionCancelButton', 'employeeSalaryAdvanceDialog', 'employeeSalaryAdvanceTitle',
        'employeeSalaryAdvanceAmountInput', 'employeeSalaryAdvanceCashboxSelect', 'employeeSalaryAdvanceCommentInput',
        'employeeSalaryAdvanceConfirmButton', 'employeeSalaryAdvanceCancelButton',
      ]) els[id] = document.getElementById(id);
    }

    function hydrateRepairOrderPaymentsUiRefs() {
      els.repairOrderPaymentsModal = document.getElementById('repairOrderPaymentsModal');
      els.repairOrderPaymentsMeta = document.getElementById('repairOrderPaymentsMeta');
      els.repairOrderPaymentsList = document.getElementById('repairOrderPaymentsList');
      els.repairOrderPaymentCashbox = document.getElementById('repairOrderPaymentCashbox');
      els.repairOrderPaymentAmount = document.getElementById('repairOrderPaymentAmount');
      els.repairOrderPaymentNote = document.getElementById('repairOrderPaymentNote');
      els.repairOrderPaymentAddButton = document.getElementById('repairOrderPaymentAddButton');
    }

    function bindRepairOrderPaymentsUiEvents() {
      if (state.repairOrderPaymentsUiBound) return;
      hydrateRepairOrderPaymentsUiRefs();
      els.repairOrderPaymentAddButton?.addEventListener('click', addRepairOrderPayment);
      els.repairOrderPaymentsList?.addEventListener('click', handleRepairOrderPaymentsListClick);
      els.repairOrderPaymentCashbox?.addEventListener('change', handleRepairOrderPaymentsFormChange);
      els.repairOrderPaymentAmount?.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          addRepairOrderPayment();
        }
      });
      els.repairOrderPaymentNote?.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          addRepairOrderPayment();
        }
      });
      state.repairOrderPaymentsUiBound = true;
    }

    function aiChatContextCardLabel(card = state.activeCard) {
      const payload = currentCardPayload();
      const cardId = String(card?.id || state.editingId || payload?.id || '').trim();
      const cardTitle = String(payload?.title || card?.title || '').trim();
      const cardVehicle = String(payload?.vehicle || card?.vehicle || '').trim();
      if (!cardId && !cardTitle && !cardVehicle) return 'AI-ЧАТ · СВОБОДНАЯ СЕССИЯ';
      const parts = ['AI-ЧАТ', 'КАРТОЧКА' + (cardId ? ' #' + cardId : '')];
      if (cardVehicle) parts.push(cardVehicle);
      if (cardTitle) parts.push(cardTitle);
      return parts.join(' · ');
    }

    function aiChatContextRepairOrderLabel(repairOrder = null) {
      const order = repairOrder && typeof repairOrder === 'object' ? repairOrder : {};
      const repairOrderNumber = String(order?.number || order?.id || '').trim();
      const statusLabel = String(order?.status_label || order?.status || '').trim();
      const source = repairOrder && typeof repairOrder === 'object' ? repairOrder : {};
      if (!repairOrderNumber && !statusLabel) return '';
      const parts = ['ЗАКАЗ-НАРЯД' + (repairOrderNumber ? ' #' + repairOrderNumber : '')];
      if (statusLabel) parts.push(statusLabel);
      return parts.join(' · ');
    }

    function aiChatActiveRepairOrderScope() {
      const currentCard = state.activeCard && typeof state.activeCard === 'object' ? state.activeCard : null;
      if (!currentCard) return null;
      const cardDraft = repairOrderCardDraft(currentCard, currentCard?.repair_order || {});
      if (els.repairOrderModal?.classList.contains('is-open')) {
        return readRepairOrderFromForm();
      }
      return cardDraft;
    }

    function aiWallDigestShortText(source, fallback = '') {
      const value = String(source || fallback || '').replace(/\r?\n/g, ' ').replace(/\s+/g, ' ').trim();
      if (!value) return '';
      if (value.length <= 160) return value;
      return value.slice(0, 157).replace(/[,.;:-]+$/, '') + '…';
    }

    const AI_COMPACT_CONTEXT_LIMITS = Object.freeze({
      wall_key_facts: 4,
      wall_notable_changes: 3,
      wall_important_notes: 5,
      wall_vehicle_signals: 4,
      wall_client_signals: 4,
      wall_work_signals: 4,
      wall_symptom_signals: 4,
      wall_agreement_signals: 4,
      card_key_fields: 6,
      card_ai_facts: 6,
      repair_key_fields: 6,
      repair_ai_facts: 8,
      repair_work_summary: 4,
      repair_material_summary: 4,
      attachment_items: 8,
      attachment_label: 96,
    });

    function aiCompactTrimList(list, limit = 0) {
      if (!Array.isArray(list)) return [];
      const normalizedLimit = finiteNumber(limit);
      if (!Number.isFinite(normalizedLimit) || normalizedLimit <= 0) return list.slice();
      return list.slice(0, normalizedLimit);
    }

    function aiCompactTrimText(source, fallback = '', limit = 160) {
      const value = aiWallDigestShortText(source, fallback);
      const normalizedLimit = finiteNumber(limit);
      if (!Number.isFinite(normalizedLimit) || normalizedLimit <= 0 || value.length <= normalizedLimit) return value;
      return value.slice(0, Math.max(0, normalizedLimit - 1)).replace(/[,.;:-]+$/, '') + '…';
    }

    function aiCompactPickFields(source, fields = []) {
      const payload = source && typeof source === 'object' ? source : {};
      return fields.reduce((result, fieldName) => {
        if (fieldName in payload && payload[fieldName] !== undefined && payload[fieldName] !== null) {
          result[fieldName] = payload[fieldName];
        }
        return result;
      }, {});
    }

    function aiCompactContextPacketSignature(packet) {
      const source = packet && typeof packet === 'object' ? packet : {};
      const card = source.card_context && typeof source.card_context === 'object' ? source.card_context : {};
      const repairOrder = source.repair_order_context && typeof source.repair_order_context === 'object' ? source.repair_order_context : {};
      const wallDigest = source.wall_digest && typeof source.wall_digest === 'object' ? source.wall_digest : {};
      const attachments = source.attachments_intake && typeof source.attachments_intake === 'object' ? source.attachments_intake : {};
      return [
        String(source.kind || '').trim(),
        String(source.surface || '').trim(),
        String(source.card_id || '').trim(),
        String(source.repair_order_id || '').trim(),
        String(card.summary_label || '').trim(),
        String(card.card_id || '').trim(),
        String(repairOrder.summary_label || '').trim(),
        String(repairOrder.repair_order_id || '').trim(),
        String(wallDigest.generated_at || '').trim(),
        String(wallDigest.summary_label || wallDigest.label || '').trim(),
        String(wallDigest.view || '').trim(),
        String(attachments.label || '').trim(),
        String(attachments.total_attachment_count || '').trim(),
        String(attachments.card_attachment_count || '').trim(),
        String(attachments.repair_order_attachment_count || '').trim(),
        String(attachments.items?.[0]?.attachment_id || '').trim(),
      ].join('::');
    }

    function buildAiFullCardEnrichmentContextPacket() {
      const packet = buildAiCompactContextPacket();
      return {
        ...packet,
        kind: 'compact_context',
        scenario_id: 'full_card_enrichment',
        scenario_kind: 'full_card_enrichment',
        scenario_context_kind: 'full_card_enrichment',
      };
    }

    function aiWallDigestEventSummary(event) {
      if (!event || typeof event !== 'object') return '';
      const parts = [];
      const timestamp = String(event.timestamp || '').trim();
      const actor = String(event.actor_name || '').trim();
      const card = String(event.card_short_id || event.card_id || '').trim();
      const message = aiWallDigestShortText(event.message || event.details_text || event.card_heading || '');
      if (timestamp) parts.push(timestamp);
      if (actor) parts.push(actor);
      if (card) parts.push(card);
      if (message) parts.push(message);
      return parts.join(' · ');
    }

    function aiWallDigestCardSignal(card) {
      const payload = card && typeof card === 'object' ? card : {};
      const cardId = String(payload.short_id || payload.id || '').trim();
      const vehicle = String(payload.vehicle || '').trim();
      const title = String(payload.title || '').trim();
      const columnLabel = String(payload.column_label || payload.column || '').trim();
      const status = String(payload.status || '').trim();
      const repairOrder = payload.repair_order && typeof payload.repair_order === 'object' ? payload.repair_order : {};
      const signalParts = [];
      if (vehicle) signalParts.push(vehicle);
      if (title) signalParts.push(title);
      if (repairOrder.client) signalParts.push('клиент: ' + aiWallDigestShortText(repairOrder.client, repairOrder.client));
      if (repairOrder.reason) signalParts.push('симптом: ' + aiWallDigestShortText(repairOrder.reason, repairOrder.reason));
      if (repairOrder.comment || repairOrder.note) signalParts.push('договорённость: ' + aiWallDigestShortText(repairOrder.comment || repairOrder.note, repairOrder.comment || repairOrder.note));
      if (repairOrder.works?.length) signalParts.push('работы: ' + repairOrder.works.length);
      if (repairOrder.materials?.length) signalParts.push('материалы: ' + repairOrder.materials.length);
      if (status) signalParts.push('статус: ' + status);
      if (columnLabel) signalParts.push('колонка: ' + columnLabel);
      return {
        card_id: cardId,
        summary: signalParts.join(' · '),
      };
    }

    function buildAiWallDigestPacket(wall = state.gptWall) {
      const source = wall && typeof wall === 'object' ? wall : null;
      const meta = source?.meta && typeof source.meta === 'object' ? source.meta : {};
      const boardContext = source?.board_context && typeof source.board_context === 'object' ? source.board_context : {};
      const cards = Array.isArray(source?.cards) ? source.cards : [];
      const events = Array.isArray(source?.events) ? source.events : [];
      const stickies = Array.isArray(source?.stickies) ? source.stickies : [];
      const orderedCards = cards.slice().sort((left, right) => {
        const leftKey = String(right?.updated_at || right?.created_at || right?.id || '').trim();
        const rightKey = String(left?.updated_at || left?.created_at || left?.id || '').trim();
        return leftKey.localeCompare(rightKey);
      });
      const priorityCards = aiCompactTrimList(orderedCards, 5);
      const keyFacts = [
        meta.columns !== undefined ? 'Колонок: ' + meta.columns : '',
        meta.active_cards !== undefined ? 'Активных карточек: ' + meta.active_cards : '',
        meta.archived_cards !== undefined ? 'Архивных карточек: ' + meta.archived_cards : '',
        meta.stickies !== undefined ? 'Стикеров: ' + meta.stickies : '',
        meta.events_total !== undefined ? 'Событий: ' + meta.events_total : '',
      ].filter(Boolean);
      const notableChanges = aiCompactTrimList(events, AI_COMPACT_CONTEXT_LIMITS.wall_notable_changes).map((event) => aiWallDigestEventSummary(event)).filter(Boolean);
      const importantNotes = [];
      for (const sticky of aiCompactTrimList(stickies, AI_COMPACT_CONTEXT_LIMITS.wall_important_notes)) {
        const stickyText = aiCompactTrimText(sticky?.text || sticky?.content || sticky?.message || '');
        if (stickyText) importantNotes.push(stickyText);
      }
      for (const card of priorityCards) {
        const signal = aiWallDigestCardSignal(card);
        if (signal.summary) importantNotes.push(signal.card_id ? signal.card_id + ': ' + signal.summary : signal.summary);
      }
      const vehicleSignals = [];
      const clientSignals = [];
      const workSignals = [];
      const symptomSignals = [];
      const agreementSignals = [];
      for (const card of priorityCards) {
        const repairOrder = card?.repair_order && typeof card.repair_order === 'object' ? card.repair_order : {};
        const cardLabel = String(card?.short_id || card?.id || '').trim();
        const vehicle = String(card?.vehicle || repairOrder?.vehicle || '').trim();
        if (vehicle) vehicleSignals.push((cardLabel ? cardLabel + ': ' : '') + vehicle);
        if (repairOrder.client) clientSignals.push((cardLabel ? cardLabel + ': ' : '') + aiCompactTrimText(repairOrder.client, repairOrder.client));
        if (repairOrder.works?.length || repairOrder.materials?.length) {
          workSignals.push((cardLabel ? cardLabel + ': ' : '') + 'работы ' + (repairOrder.works?.length || 0) + ' / материалы ' + (repairOrder.materials?.length || 0));
        }
        if (repairOrder.reason || card?.description) symptomSignals.push((cardLabel ? cardLabel + ': ' : '') + aiCompactTrimText(repairOrder.reason || card?.description || '', repairOrder.reason || card?.description || ''));
        if (repairOrder.comment || repairOrder.note || repairOrder.prepayment_display) {
          agreementSignals.push((cardLabel ? cardLabel + ': ' : '') + aiCompactTrimText(repairOrder.comment || repairOrder.note || repairOrder.prepayment_display || '', repairOrder.comment || repairOrder.note || repairOrder.prepayment_display || ''));
        }
      }
      const summaryLabel = source
        ? 'СТЕНА · КОМПАКТНЫЙ ДАЙДЖЕСТ'
        : 'СТЕНА · ДАЙДЖЕСТ НЕДОСТУПЕН';
      return {
        kind: 'wall_digest',
        source_kind: source ? 'gpt_wall' : 'none',
        has_wall: Boolean(source),
        label: summaryLabel,
        summary_label: summaryLabel,
        generated_at: String(meta.generated_at || '').trim(),
        view: normalizeGptWallView(state.gptWallView),
        board_label: String(boardContext?.board_name || boardContext?.label || '').trim(),
        key_facts: aiCompactTrimList(keyFacts, AI_COMPACT_CONTEXT_LIMITS.wall_key_facts),
        notable_changes: aiCompactTrimList(notableChanges, AI_COMPACT_CONTEXT_LIMITS.wall_notable_changes),
        important_notes: aiCompactTrimList(importantNotes, AI_COMPACT_CONTEXT_LIMITS.wall_important_notes),
        vehicle_signals: aiCompactTrimList(vehicleSignals, AI_COMPACT_CONTEXT_LIMITS.wall_vehicle_signals),
        client_signals: aiCompactTrimList(clientSignals, AI_COMPACT_CONTEXT_LIMITS.wall_client_signals),
        work_signals: aiCompactTrimList(workSignals, AI_COMPACT_CONTEXT_LIMITS.wall_work_signals),
        symptom_signals: aiCompactTrimList(symptomSignals, AI_COMPACT_CONTEXT_LIMITS.wall_symptom_signals),
        agreement_signals: aiCompactTrimList(agreementSignals, AI_COMPACT_CONTEXT_LIMITS.wall_agreement_signals),
        summary_text: [
          summaryLabel,
          aiCompactTrimList(keyFacts, AI_COMPACT_CONTEXT_LIMITS.wall_key_facts).join(' · '),
          aiCompactTrimList(notableChanges, AI_COMPACT_CONTEXT_LIMITS.wall_notable_changes).join(' · '),
          aiCompactTrimList(importantNotes, AI_COMPACT_CONTEXT_LIMITS.wall_important_notes).join(' · '),
        ].filter(Boolean).join('\n'),
      };
    }

    function buildAiCardContextPacket(card = state.activeCard, repairOrder = null, wallDigest = null) {
      const sourceCard = card && typeof card === 'object' ? card : null;
      const payload = currentCardPayload();
      const activeRepairOrder = repairOrder && typeof repairOrder === 'object' ? repairOrder : aiChatActiveRepairOrderScope();
      const digest = wallDigest && typeof wallDigest === 'object' ? wallDigest : buildAiWallDigestPacket();
      const cardId = String(sourceCard?.id || state.editingId || payload?.id || '').trim();
      const cardShortId = String(sourceCard?.short_id || cardId || '').trim();
      const cardTitle = String(payload?.title || sourceCard?.title || '').trim();
      const cardVehicle = String(payload?.vehicle || sourceCard?.vehicle || '').trim();
      const cardColumn = String(payload?.column || sourceCard?.column || '').trim();
      const columnLabel = String(sourceCard?.column_label || '').trim();
      const status = String(sourceCard?.status || '').trim();
      const description = aiWallDigestShortText(payload?.description || sourceCard?.description || '', payload?.description || sourceCard?.description || '');
      const vehicleProfile = payload?.vehicle_profile && typeof payload.vehicle_profile === 'object'
        ? payload.vehicle_profile
        : (sourceCard?.vehicle_profile && typeof sourceCard.vehicle_profile === 'object' ? sourceCard.vehicle_profile : {});
      const compactProfileSource = payload?.vehicle_profile_compact && typeof payload.vehicle_profile_compact === 'object'
        ? payload.vehicle_profile_compact
        : vehicleProfile;
      const repairOrderLabel = aiChatContextRepairOrderLabel(activeRepairOrder);
      const keyFields = [
        cardVehicle ? { key: 'vehicle', label: 'Машина', value: cardVehicle } : null,
        cardTitle ? { key: 'title', label: 'Краткая суть', value: cardTitle } : null,
        status ? { key: 'status', label: 'Статус', value: status } : null,
        cardColumn || columnLabel ? { key: 'column', label: 'Колонка', value: columnLabel || cardColumn } : null,
        description ? { key: 'description', label: 'Описание', value: description } : null,
        sourceCard?.attachment_count !== undefined ? { key: 'attachments', label: 'Вложения', value: String(sourceCard.attachment_count) } : null,
        sourceCard?.events_count !== undefined ? { key: 'events', label: 'События', value: String(sourceCard.events_count) } : null,
      ].filter(Boolean);
      const aiRelevantFacts = {
        client: String(activeRepairOrder?.client || '').trim(),
        machine: String(activeRepairOrder?.vehicle || cardVehicle || vehicleProfile?.display_name || '').trim(),
        symptoms: String(activeRepairOrder?.reason || payload?.description || '').trim(),
        works: Array.isArray(activeRepairOrder?.works)
          ? activeRepairOrder.works.slice(0, 5).map((row) => aiWallDigestShortText(row?.name || row?.title || row?.work_name || row?.description || '', row?.name || row?.title || row?.work_name || row?.description || '')).filter(Boolean)
          : [],
        notes: [
          String(activeRepairOrder?.comment || '').trim(),
          String(activeRepairOrder?.note || '').trim(),
          String(activeRepairOrder?.prepayment_display || '').trim(),
        ].filter(Boolean),
      };
      return {
        kind: 'card_context',
        source_kind: sourceCard ? 'card' : 'workspace',
        card_id: cardId,
        card_short_id: cardShortId,
        title: cardTitle,
        summary_label: [cardShortId || cardId || 'CARD', cardVehicle, cardTitle].filter(Boolean).join(' · '),
        status,
        column: cardColumn,
        column_label: columnLabel,
        key_fields: aiCompactTrimList(keyFields, AI_COMPACT_CONTEXT_LIMITS.card_key_fields),
        ai_relevant_facts: aiRelevantFacts,
        repair_order_label: repairOrderLabel,
        wall_digest_label: String(digest?.label || '').trim(),
        wall_digest_summary: aiCompactTrimText(digest?.summary_text || '', digest?.summary_text || '', 360),
        wall_digest_key_facts: aiCompactTrimList(Array.isArray(digest?.key_facts) ? digest.key_facts : [], 4),
        wall_digest_notable_changes: aiCompactTrimList(Array.isArray(digest?.notable_changes) ? digest.notable_changes : [], 3),
        wall_digest_available: Boolean(digest?.has_wall),
        attachment_count: finiteNonNegativeNumber(sourceCard?.attachment_count),
        events_count: finiteNonNegativeNumber(sourceCard?.events_count),
        vehicle_profile_compact: aiCompactPickFields(compactProfileSource, [
          'make_display', 'model_display', 'production_year', 'mileage', 'vin',
          'engine_model', 'gearbox_model', 'drivetrain', 'display_name', 'has_any_data',
          'source_summary', 'source_confidence', 'data_completion_state',
          'manual_fields', 'autofilled_fields', 'tentative_fields', 'warnings',
        ]),
      };
    }

    function buildAiRepairOrderContextPacket(repairOrder = null, card = state.activeCard, wallDigest = null) {
      const sourceCard = card && typeof card === 'object' ? card : null;
      const activeRepairOrder = repairOrder && typeof repairOrder === 'object'
        ? repairOrder
        : (sourceCard?.repair_order && typeof sourceCard.repair_order === 'object'
          ? sourceCard.repair_order
          : aiChatActiveRepairOrderScope());
      const digest = wallDigest && typeof wallDigest === 'object' ? wallDigest : buildAiWallDigestPacket();
      const repairOrderId = String(activeRepairOrder?.id || activeRepairOrder?.number || '').trim();
      const number = String(activeRepairOrder?.number || '').trim();
      const status = String(activeRepairOrder?.status || '').trim();
      const statusLabel = String(activeRepairOrder?.status_label || '').trim();
      const vehicleId = String(activeRepairOrder?.vehicle_id || sourceCard?.vehicle_id || '').trim();
      const client = String(activeRepairOrder?.client || '').trim();
      const phone = String(activeRepairOrder?.phone || '').trim();
      const vehicle = String(activeRepairOrder?.vehicle || sourceCard?.vehicle || '').trim();
      const licensePlate = String(activeRepairOrder?.license_plate || '').trim();
      const vin = String(activeRepairOrder?.vin || '').trim();
      const mileage = String(activeRepairOrder?.mileage || '').trim();
      const paymentMethod = String(activeRepairOrder?.payment_method || '').trim();
      const paymentMethodLabel = String(activeRepairOrder?.payment_method_label || '').trim();
      const paymentStatus = String(activeRepairOrder?.payment_status || '').trim();
      const paymentStatusLabel = String(activeRepairOrder?.payment_status_label || '').trim();
      const grandTotal = String(activeRepairOrder?.grand_total || '').trim();
      const dueTotal = String(activeRepairOrder?.due_total || '').trim();
      const subtotalTotal = String(activeRepairOrder?.subtotal_total || '').trim();
      const taxesTotal = String(activeRepairOrder?.taxes_total || '').trim();
      const paidTotal = String(activeRepairOrder?.paid_total_display || activeRepairOrder?.paid_total || activeRepairOrder?.prepayment_display || activeRepairOrder?.prepayment || '').trim();
      const reason = aiWallDigestShortText(activeRepairOrder?.reason || sourceCard?.description || '', activeRepairOrder?.reason || sourceCard?.description || '');
      const comment = aiWallDigestShortText(activeRepairOrder?.comment || '', activeRepairOrder?.comment || '');
      const note = aiWallDigestShortText(activeRepairOrder?.note || '', activeRepairOrder?.note || '');
      const works = Array.isArray(activeRepairOrder?.works) ? activeRepairOrder.works : [];
      const materials = Array.isArray(activeRepairOrder?.materials) ? activeRepairOrder.materials : [];
      const payments = Array.isArray(activeRepairOrder?.payments) ? activeRepairOrder.payments : [];
      const workSummary = works.slice(0, 5).map((row) => {
        const label = aiWallDigestShortText(row?.name || row?.title || row?.work_name || '', row?.name || row?.title || row?.work_name || '');
        const quantity = String(row?.quantity || '').trim();
        const total = String(row?.total || '').trim();
        return [label, quantity ? 'x' + quantity : '', total ? 'итого ' + total : ''].filter(Boolean).join(' · ');
      }).filter(Boolean);
      const materialSummary = materials.slice(0, 5).map((row) => {
        const label = aiWallDigestShortText(row?.name || row?.title || row?.work_name || '', row?.name || row?.title || row?.work_name || '');
        const quantity = String(row?.quantity || '').trim();
        const total = String(row?.total || '').trim();
        return [label, quantity ? 'x' + quantity : '', total ? 'итого ' + total : ''].filter(Boolean).join(' · ');
      }).filter(Boolean);
      const aiRelevantFacts = {
        client,
        phone,
        vehicle,
        vin,
        mileage,
        reason,
        comment,
        note,
        works: workSummary,
        materials: materialSummary,
        payments_count: payments.length,
        payment_method: paymentMethod,
        payment_method_label: paymentMethodLabel,
        payment_status: paymentStatus,
        payment_status_label: paymentStatusLabel,
        grand_total: grandTotal,
        due_total: dueTotal,
        subtotal_total: subtotalTotal,
        taxes_total: taxesTotal,
        paid_total: paidTotal,
      };
      const keyFields = [
        number ? { key: 'number', label: 'Номер', value: number } : null,
        status ? { key: 'status', label: 'Статус', value: statusLabel ? status + ' · ' + statusLabel : status } : null,
        client ? { key: 'client', label: 'Клиент', value: client } : null,
        vehicle ? { key: 'vehicle', label: 'Машина', value: vehicle } : null,
        vehicleId ? { key: 'vehicle_id', label: 'ID машины', value: vehicleId } : null,
        licensePlate ? { key: 'license_plate', label: 'Номерной знак', value: licensePlate } : null,
        vin ? { key: 'vin', label: 'VIN', value: vin } : null,
        mileage ? { key: 'mileage', label: 'Пробег', value: mileage } : null,
        paymentStatusLabel || paymentStatus ? { key: 'payment_status', label: 'Платежный статус', value: paymentStatusLabel || paymentStatus } : null,
        grandTotal ? { key: 'grand_total', label: 'Итог', value: grandTotal } : null,
        dueTotal ? { key: 'due_total', label: 'Остаток', value: dueTotal } : null,
      ].filter(Boolean);
      const summaryLabel = [number || repairOrderId || 'RO', vehicle, client || statusLabel || status].filter(Boolean).join(' · ');
      return {
        kind: 'repair_order_context',
        source_kind: activeRepairOrder ? 'repair_order' : 'workspace',
        repair_order_id: repairOrderId,
        repair_order_number: number,
        repair_order_status: status,
        repair_order_status_label: statusLabel,
        summary_label: summaryLabel,
        key_fields: aiCompactTrimList(keyFields, AI_COMPACT_CONTEXT_LIMITS.repair_key_fields),
        ai_relevant_facts: aiRelevantFacts,
        work_summary: aiCompactTrimList(workSummary, AI_COMPACT_CONTEXT_LIMITS.repair_work_summary),
        material_summary: aiCompactTrimList(materialSummary, AI_COMPACT_CONTEXT_LIMITS.repair_material_summary),
        notes_summary: aiCompactTrimList([reason, comment, note].filter(Boolean), 3),
        payment_summary: {
          payment_method: paymentMethod,
          payment_method_label: paymentMethodLabel,
          payment_status: paymentStatus,
          payment_status_label: paymentStatusLabel,
          paid_total: paidTotal,
          subtotal_total: subtotalTotal,
          taxes_total: taxesTotal,
          grand_total: grandTotal,
          due_total: dueTotal,
        },
        client_label: client,
        vehicle_label: vehicle,
        vehicle_id: vehicleId,
        license_plate: licensePlate,
        attached_card_id: String(sourceCard?.id || '').trim(),
        wall_digest_label: String(digest?.summary_label || digest?.label || '').trim(),
        wall_digest_summary: String(digest?.summary_text || '').trim(),
        wall_digest_key_facts: aiCompactTrimList(Array.isArray(digest?.key_facts) ? digest.key_facts : [], 4),
        wall_digest_notable_changes: aiCompactTrimList(Array.isArray(digest?.notable_changes) ? digest.notable_changes : [], 3),
      };
    }

    function buildAiAttachmentIntakePacket(card = state.activeCard, repairOrder = aiChatActiveRepairOrderScope(), wallDigest = null) {
      const sourceCard = card && typeof card === 'object' ? card : null;
      const sourceRepairOrder = repairOrder && typeof repairOrder === 'object' ? repairOrder : null;
      const digest = wallDigest && typeof wallDigest === 'object'
        ? wallDigest
        : buildAiWallDigestPacket();
      const cardAttachments = Array.isArray(sourceCard?.attachments) ? sourceCard.attachments : [];
      const repairOrderAttachments = Array.isArray(sourceRepairOrder?.attachments) ? sourceRepairOrder.attachments : [];
      const sourceAttachments = [];
      cardAttachments.forEach((attachment) => {
        if (!attachment || typeof attachment !== 'object' || attachment.removed) return;
        sourceAttachments.push({
          source_kind: 'card',
          source_id: String(sourceCard?.id || '').trim(),
          attachment: attachment,
        });
      });
      repairOrderAttachments.forEach((attachment) => {
        if (!attachment || typeof attachment !== 'object' || attachment.removed) return;
        sourceAttachments.push({
          source_kind: 'repair_order',
          source_id: String(sourceRepairOrder?.id || sourceRepairOrder?.number || '').trim(),
          attachment: attachment,
        });
      });
      const normalizedItems = sourceAttachments.slice(0, AI_COMPACT_CONTEXT_LIMITS.attachment_items).map((item) => {
        const attachment = item.attachment && typeof item.attachment === 'object' ? item.attachment : {};
        const fileName = String(attachment.file_name || attachment.name || '').trim();
        const mimeType = normalizeAttachmentMimeType(attachment.mime_type || attachment.type || '');
        const fileExtension = attachmentExtension(fileName);
        const fileTypeLabel = mimeType
          ? mimeType
          : (fileExtension ? attachmentMimeTypeFromExtension(fileExtension) : '');
        const contentHint = aiCompactTrimText([
          fileExtension ? fileExtension.replace(/^\./, '').toUpperCase() : '',
          mimeType.startsWith('image/') ? 'IMAGE' : '',
          mimeType === 'application/pdf' ? 'PDF' : '',
          attachment.size_bytes !== undefined ? formatBytes(finiteNonNegativeNumber(attachment.size_bytes)) : '',
        ].filter(Boolean).join(' · '), '', AI_COMPACT_CONTEXT_LIMITS.attachment_label);
        const aiReady = Boolean(fileName || fileTypeLabel || attachment.size_bytes !== undefined);
        return {
          attachment_id: String(attachment.id || '').trim(),
          source_kind: item.source_kind,
          source_id: item.source_id,
          file_name: fileName,
          file_type: fileTypeLabel || mimeType || 'application/octet-stream',
          file_extension: fileExtension,
          content_hint: contentHint || (aiReady ? 'AI-READY' : 'NOT READY'),
          ai_ready: aiReady,
          has_text_hint: Boolean(fileExtension && ['.txt', '.doc', '.docx', '.pdf'].includes(fileExtension.toLowerCase()) || String(fileName || '').toLowerCase().includes('scan') || String(fileName || '').toLowerCase().includes('photo')),
          size_bytes: finiteNonNegativeNumber(attachment.size_bytes),
          created_at: String(attachment.created_at || attachment.created || '').trim(),
        };
      });
      const cardCount = cardAttachments.filter((attachment) => attachment && typeof attachment === 'object' && !attachment.removed).length;
      const repairOrderCount = repairOrderAttachments.filter((attachment) => attachment && typeof attachment === 'object' && !attachment.removed).length;
      const label = normalizedItems.length
        ? 'ВЛОЖЕНИЯ · ' + normalizedItems.length + ' ГОТОВЫ'
        : 'ВЛОЖЕНИЯ · НЕ ДОСТУПНЫ';
      return {
        kind: 'attachments_intake',
        source_kind: sourceAttachments.length ? (sourceCard?.id ? 'card' : 'repair_order') : 'workspace',
        ready: Boolean(sourceAttachments.length),
        card_attachment_count: cardCount,
        repair_order_attachment_count: repairOrderCount,
        total_attachment_count: normalizedItems.length,
        label: aiCompactTrimText(label, label, AI_COMPACT_CONTEXT_LIMITS.attachment_label),
        summary_label: aiCompactTrimText(label, label, AI_COMPACT_CONTEXT_LIMITS.attachment_label),
        items: normalizedItems,
        card_attachment_ids: aiCompactTrimList(normalizedItems.filter((item) => item.source_kind === 'card').map((item) => item.attachment_id).filter(Boolean), AI_COMPACT_CONTEXT_LIMITS.attachment_ids),
        repair_order_attachment_ids: aiCompactTrimList(normalizedItems.filter((item) => item.source_kind === 'repair_order').map((item) => item.attachment_id).filter(Boolean), AI_COMPACT_CONTEXT_LIMITS.attachment_ids),
        attachment_sources: {
          card: cardCount,
          repair_order: repairOrderCount,
        },
        wall_digest_label: String(digest?.summary_label || digest?.label || '').trim(),
      };
    }

    function buildAiCompactContextPacket() {
      const card = state.activeCard && typeof state.activeCard === 'object' ? state.activeCard : null;
      const currentCard = card ? {
        id: String(card.id || '').trim(),
        title: String(card.title || '').trim(),
        vehicle: String(card.vehicle || '').trim(),
        column: String(card.column || '').trim(),
        status: String(card.status || '').trim(),
      } : null;
      const repairOrder = aiChatActiveRepairOrderScope();
      const repairOrderId = String(repairOrder?.id || repairOrder?.number || '').trim();
      const cardLabel = aiChatContextCardLabel(card);
      const repairOrderLabel = aiChatContextRepairOrderLabel(repairOrder);
      const wall = state.gptWall && typeof state.gptWall === 'object' ? state.gptWall : null;
      const wallDigest = buildAiWallDigestPacket(wall);
      const cardContext = buildAiCardContextPacket(card, repairOrder, wallDigest);
      const repairOrderContext = buildAiRepairOrderContextPacket(repairOrder, card, wallDigest);
      const attachmentsIntake = buildAiAttachmentIntakePacket(card, repairOrder, wallDigest);
      const wallView = normalizeGptWallView(state.gptWallView);
      const wallMeta = wall?.meta && typeof wall.meta === 'object' ? wall.meta : {};
      const wallLabel = wall
        ? 'СТЕНА · ' + (wallView === 'event_log' ? 'ЖУРНАЛ СОБЫТИЙ' : 'СОДЕРЖАНИЕ ДОСКИ')
        : 'СТЕНА · НЕ ЗАГРУЖЕНА';
      const packetDraft = {
        kind: 'compact_context',
        surface: 'ai_chat',
        source_kind: currentCard ? 'card' : 'workspace',
        card_id: String(currentCard?.id || '').trim(),
        card_label: cardLabel,
        card_scope: currentCard,
        repair_order_id: repairOrderId,
        repair_order_label: repairOrderLabel,
        repair_order_scope: repairOrder && typeof repairOrder === 'object' ? repairOrder : null,
        card_context: cardContext,
        repair_order_context: repairOrderContext,
        repair_order_context_label: String(repairOrderContext?.summary_label || repairOrderLabel || '').trim(),
        wall_context: {
          kind: 'wall',
          source_kind: wall ? 'gpt_wall' : 'none',
          has_wall: Boolean(wall),
          view: wallView,
          status: String(wallMeta.status || '').trim(),
          revision: String(wallMeta.revision || '').trim(),
          label: wallLabel,
        },
        wall_digest: wallDigest,
        attachments_intake: attachmentsIntake,
        context_label: repairOrderLabel ? cardLabel + ' · ' + repairOrderLabel : cardLabel,
        has_card_scope: Boolean(currentCard?.id),
        has_repair_order_scope: Boolean(repairOrderId),
      };
      const cache = state.aiCompactContextCache && typeof state.aiCompactContextCache === 'object'
        ? state.aiCompactContextCache
        : { signature: '', packet: null };
      const signature = aiCompactContextPacketSignature(packetDraft);
      if (cache.signature === signature && cache.packet && typeof cache.packet === 'object') {
        return cache.packet;
      }
      state.aiCompactContextCache = { signature, packet: packetDraft };
      return packetDraft;
    }

    function bindEmployeesUiEvents() {
      if (state.employeesUiBound) return;
      hydrateEmployeesUiRefs();
      els.employeesCreateButton?.addEventListener('click', addEmployeeFromForm);
      els.employeeSaveButton?.addEventListener('click', saveEmployee);
      els.employeeDeleteButton?.addEventListener('click', deleteEmployee);
      els.employeeSalaryModeInput?.addEventListener('change', syncEmployeeSalaryModeUi);
      els.employeesMonthInput?.addEventListener('change', handleEmployeesMonthChange);
      els.employeeSalaryReconciliationPeriodMode?.addEventListener('change', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationDaysInput?.addEventListener('input', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationDaysInput?.addEventListener('change', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationDateFromInput?.addEventListener('input', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationDateFromInput?.addEventListener('change', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationDateToInput?.addEventListener('input', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationDateToInput?.addEventListener('change', handleEmployeeSalaryReconciliationPeriodChange);
      els.employeeSalaryReconciliationOpenButton?.addEventListener('click', openSelectedEmployeeSalaryReconciliationPrint);
      els.employeeSalaryReconciliationCancelButton?.addEventListener('click', closeEmployeeSalaryReconciliationPeriodDialog);
      els.employeesList?.addEventListener('click', handleEmployeesListClick);
      els.employeesDetailTable?.addEventListener('click', handleEmployeesDetailClick);
      els.employeesModal?.addEventListener('input', handleEmployeesModalFormInput);
      els.employeesModal?.addEventListener('change', handleEmployeesModalFormInput);
      els.employeesModal?.addEventListener('keydown', handleEmployeesModalKeydown);
      els.employeesModal?.addEventListener('click', handleEmployeesModalOverlayClick);
      els.employeeSalaryModal?.addEventListener('input', handleEmployeeSalaryModalInput);
      els.employeeSalaryModal?.addEventListener('change', handleEmployeeSalaryModalInput);
      els.employeeSalaryModal?.addEventListener('keydown', handleEmployeeSalaryModalKeydown);
      els.employeeSalaryModal?.addEventListener('click', handleEmployeeSalaryActionButtonsClick);
      state.employeesUiBound = true;
    }

    async function api(path, options = {}) {
      const perfToken = perfStart('api:' + String(path || '').split('?')[0]);
      const request = { method: options.method || 'GET', headers: {}, cache: 'no-store' };
      const requestOperatorSessionToken = state.operatorSessionToken;
      const requestViewerStateGeneration = state.viewerStateGeneration;
      // A fresh profile replaces this set. Prior responses can only trigger a recheck.
      const requestProfileDenials = state.operatorProfileDenials;
      const isCurrentViewer = () => requestViewerStateGeneration === state.viewerStateGeneration
        && requestOperatorSessionToken === state.operatorSessionToken
        && !options.signal?.aborted && !options.readController?.signal.aborted;
      if (options.signal) request.signal = options.signal;
      if (options.body) {
        request.method = options.method || 'POST';
        request.headers['Content-Type'] = 'application/json';
        request.body = JSON.stringify(options.body);
      }
      if (state.apiToken) request.headers['Authorization'] = 'Bearer ' + state.apiToken;
      if (requestOperatorSessionToken) request.headers['X-Operator-Session'] = requestOperatorSessionToken;
      let response;
      let rawText = '';
      const retryLimit = request.method === 'GET' && options.retryRead !== false ? API_READ_RETRY_LIMIT : 0;
      for (let attempt = 0; attempt <= retryLimit; attempt += 1) {
        const requestAttempt = { ...request };
        let timeoutId = null;
        let timedOut = false;
        if (!options.signal && requestAttempt.method === 'GET') {
          const controller = options.readController || new AbortController();
          requestAttempt.signal = controller.signal;
          timeoutId = window.setTimeout(() => {
            timedOut = true;
            controller.abort();
          }, apiReadTimeoutMs());
        }
        try {
          response = await fetch(path, requestAttempt);
          rawText = await response.text();
          break;
        } catch (error) {
          if (error?.name === 'AbortError') {
            if (timedOut && attempt < retryLimit) {
              continue;
            }
            perfEnd(perfToken, { error: timedOut ? 'timeout' : error.name });
            if (timedOut) {
              throw new Error('НЕТ ОТВЕТА ОТ ДОСКИ. ПРОВЕРЬ СЕТЬ ИЛИ ПУБЛИЧНЫЙ АДРЕС.');
            }
            throw error;
          }
          if (attempt < retryLimit) {
            await delay(API_READ_RETRY_BASE_DELAY_MS * (attempt + 1));
            continue;
          }
          perfEnd(perfToken, { error: error?.name || 'network' });
          throw new Error('НЕТ СВЯЗИ С ДОСКОЙ. ПРОВЕРЬ СЕТЬ ИЛИ ПУБЛИЧНЫЙ АДРЕС.');
        } finally {
          if (timeoutId) window.clearTimeout(timeoutId);
        }
      }
      let payload = null;
      try {
        payload = rawText ? JSON.parse(rawText) : null;
      } catch (_) {
        payload = null;
      }
      const finishApiPerf = (extra = {}) => perfEnd(perfToken, {
        status: response.status,
        bytes: rawText.length,
        server_timing: response.headers.get('Server-Timing') || '',
        ...extra,
      });
      if (!payload || typeof payload !== 'object') {
        const error = new Error(response.ok
          ? 'СЕРВЕР ВЕРНУЛ НЕКОРРЕКТНЫЙ ОТВЕТ API.'
          : ('HTTP ' + response.status));
        error.code = 'invalid_json';
        error.status = response.status;
        finishApiPerf({ error: error.code });
        throw error;
      }
      if (isCurrentViewer() && response.status === 403 && payload?.error?.code === 'forbidden') {
        const permission = payload.error.details?.permission;
        const newEvidence = Boolean(permission) && requestProfileDenials === state.operatorProfileDenials
          && revokeOperatorPermission(permission);
        void refreshOperatorProfileAfterPermissionMismatch(requestOperatorSessionToken, path, newEvidence);
      }
      if (payload?.error?.details?.auth_type === 'operator_session') {
        if (response.status === 401 && isCurrentViewer()) {
          if (requestOperatorSessionToken) {
            clearOperatorSession({ openLogin: true, preserveStatus: true });
          } else {
            openOperatorLoginModal();
          }
        }
        const error = new Error(payload?.error?.message || 'Need operator login.');
        error.code = payload?.error?.code || '';
        error.status = response.status;
        finishApiPerf({ error: error.code || 'operator_session' });
        throw error;
      }
      if ((response.status === 401 || payload?.error?.code === 'unauthorized') && String(path || '').split('?')[0] === '/api/login_operator') {
        const error = new Error(payload?.error?.message || 'Неверный логин или пароль.');
        error.code = payload?.error?.code || 'unauthorized';
        finishApiPerf({ error: error.code });
        throw error;
      }
      if (response.status === 401 || payload?.error?.code === 'unauthorized') {
        const error = new Error(accessDeniedMessage());
        error.code = payload?.error?.code || 'unauthorized';
        finishApiPerf({ error: error.code });
        throw error;
      }
      if (!payload.ok) {
        const error = new Error(payload.error?.message || 'Ошибка API');
        error.code = payload?.error?.code || '';
        error.status = response.status;
        finishApiPerf({ error: error.code || 'api_error' });
        throw error;
      }
      if (!response.ok) {
        const error = new Error(payload?.error?.message || ('HTTP ' + response.status));
        error.code = payload?.error?.code || '';
        error.status = response.status;
        finishApiPerf({ error: error.code || ('http_' + response.status) });
        throw error;
      }
      finishApiPerf();
      if (isCurrentViewer() && payload?.data?.meta?.references_only === true) {
        const [route, query] = path.split('?');
        const explicit = options.body?.references_only ?? new URLSearchParams(query).get('references_only');
        const permission = route === '/api/list_employees' ? EMPLOYEES_READ_ACCESS_PERMISSION
          : route === '/api/list_cashboxes' ? EMPLOYEES_CASHBOXES_ACCESS_PERMISSION : null;
        const expectedFull = permission === EMPLOYEES_READ_ACCESS_PERMISSION
          ? operatorCanViewEmployees() : permission && operatorCanAccessEmployeesCashboxes();
        if (permission && (expectedFull || state.operatorProfileRequest?.fresh)
          && !/^(?:true|1|yes|y)$/i.test(String(explicit).trim())) {
          const newEvidence = requestProfileDenials === state.operatorProfileDenials
            && revokeOperatorPermission(permission);
          void refreshOperatorProfileAfterPermissionMismatch(requestOperatorSessionToken, path, newEvidence);
        }
      }
      if (isCurrentViewer()) notifyCashboxesMutation(path, request.method);
      return payload.data;
    }

    function setApiToken(token, { persist = true } = {}) {
      const normalized = String(token || '').trim();
      state.apiToken = normalized;
      if (!persist) return normalized;
      if (normalized) localStorage.setItem(API_TOKEN_STORAGE_KEY, normalized);
      else localStorage.removeItem(API_TOKEN_STORAGE_KEY);
      return normalized;
    }

    function consumeUrlAccessToken() {
      try {
        const url = new URL(window.location.href);
        const token = url.searchParams.get('access_token');
        if (!token) return;
        setApiToken(token);
        url.searchParams.delete('access_token');
        const cleanQuery = url.searchParams.toString();
        const cleanUrl = url.pathname + (cleanQuery ? ('?' + cleanQuery) : '') + url.hash;
        window.history.replaceState({}, document.title, cleanUrl || '/');
      } catch (_) {
        return;
      }
    }

    function withAccessToken(path) {
      const url = new URL(path, window.location.origin);
      if (state.apiToken) url.searchParams.set('access_token', state.apiToken);
      return url.pathname + url.search + url.hash;
    }

    function accessDeniedMessage() {
      if (state.apiToken) {
        return 'ДОСТУП ОТКЛОНЁН. ТОКЕН УСТАРЕЛ ИЛИ НЕ ПОДХОДИТ ДЛЯ ЭТОЙ ДОСКИ.';
      }
      return 'ЭТА ДОСКА ЗАЩИЩЕНА. ОТКРОЙ ССЫЛКУ ДОСТУПА ИЗ ОКНА ХОСТА ИЛИ ПЕРЕДАЙ access_token В URL.';
    }

    function extractDownloadName(response, fallbackName) {
      const header = response.headers.get('Content-Disposition') || '';
      const utfName = header.match(/filename\*=UTF-8''([^;]+)/i);
      if (utfName?.[1]) {
        try { return decodeURIComponent(utfName[1]); } catch (_) { return utfName[1]; }
      }
      const plainName = header.match(/filename="?([^";]+)"?/i);
      if (plainName?.[1]) return plainName[1];
      return fallbackName || 'attachment.bin';
    }

    function withObjectUrl(blob, callback, { revokeDelay = 1500 } = {}) {
      const objectUrl = URL.createObjectURL(blob);
      try {
        callback(objectUrl);
      } finally {
        setTimeout(() => URL.revokeObjectURL(objectUrl), revokeDelay);
      }
    }

    function triggerBlobDownload(blob, fileName) {
      withObjectUrl(blob, (objectUrl) => {
        const link = document.createElement('a');
        link.href = objectUrl;
        link.download = String(fileName || 'attachment.bin');
        document.body.appendChild(link);
        link.click();
        link.remove();
      });
    }

    function attachmentRequestHeaders() {
      const headers = {};
      if (state.apiToken) headers.Authorization = 'Bearer ' + state.apiToken;
      if (state.operatorSessionToken) headers['X-Operator-Session'] = state.operatorSessionToken;
      return headers;
    }

    async function fetchAttachmentBlob(url, { networkErrorMessage = 'НЕ УДАЛОСЬ ЗАГРУЗИТЬ ФАЙЛ. ПРОВЕРЬ СЕТЬ И ДОСТУП К ДОСКЕ.' } = {}) {
      const headers = attachmentRequestHeaders();
      const controller = new AbortController();
      const timeoutId = window.setTimeout(() => controller.abort(), 90000);
      try {
        let response;
        try {
          response = await fetch(url, { headers, cache: 'no-store', signal: controller.signal });
        } catch (_) {
          throw new Error(networkErrorMessage);
        }
        if (response.status === 401) throw new Error(accessDeniedMessage());
        if (!response.ok) throw new Error('ФАЙЛ НЕДОСТУПЕН: HTTP ' + response.status);
        try {
          return { response, blob: await response.blob() };
        } catch (_) {
          throw new Error(networkErrorMessage);
        }
      } finally {
        window.clearTimeout(timeoutId);
      }
    }

    async function downloadAttachment(url) {
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const apiToken = state.apiToken;
      const { response, blob } = await fetchAttachmentBlob(url, {
        networkErrorMessage: 'НЕ УДАЛОСЬ СКАЧАТЬ ФАЙЛ. ПРОВЕРЬ СЕТЬ И ДОСТУП К ДОСКЕ.',
      });
      if (
        state.viewerStateGeneration !== viewerStateGeneration
        || state.operatorSessionToken !== operatorSessionToken
        || state.apiToken !== apiToken
      ) return false;
      triggerBlobDownload(blob, extractDownloadName(response, 'attachment.bin'));
      return true;
    }

    function setOperatorLoginGateOpen(isOpen) {
      const open = Boolean(isOpen);
      document.body.classList.toggle('operator-login-gate-open', open);
      els.identityModal?.classList.toggle('operator-login-gate', open);
      const workspaceShell = document.querySelector('.shell');
      const stickyDock = document.querySelector('.sticky-dock');
      [workspaceShell, stickyDock].forEach((element) => {
        if (!(element instanceof HTMLElement)) return;
        if (open) {
          element.setAttribute('aria-hidden', 'true');
          element.setAttribute('inert', '');
        } else {
          element.removeAttribute('aria-hidden');
          element.removeAttribute('inert');
        }
      });
      if (els.identityModal) {
        els.identityModal.setAttribute('role', 'dialog');
        els.identityModal.setAttribute('aria-modal', open ? 'true' : 'false');
      }
    }

    function configureOperatorIdentityUi() {
      const title = els.identityModal?.querySelector('.dialog__title');
      if (title) title.textContent = 'ВХОД ОПЕРАТОРА';
      const loginLabel = document.querySelector('label[for="identityInput"]');
      if (loginLabel) loginLabel.textContent = 'ЛОГИН';
      if (els.identityInput) {
        els.identityInput.placeholder = 'ADMIN';
        els.identityInput.autocomplete = 'username';
      }
      if (!els.identityPassword && els.identityInput?.parentElement) {
        els.identityInput.parentElement.insertAdjacentHTML(
          'afterend',
          '<div class="field"><label for="identityPassword">ПАРОЛЬ</label><input id="identityPassword" type="password" maxlength="120" placeholder="••••••••" autocomplete="current-password"></div>'
        );
        els.identityPassword = document.getElementById('identityPassword');
      }
      if (!els.identityMeta) {
        const existingMeta = els.identityModal?.querySelector('.dialog__foot .log-row__meta');
        if (existingMeta) {
          existingMeta.id = 'identityMeta';
          els.identityMeta = existingMeta;
        }
      }
      if (els.identityMeta) {
        els.identityMeta.textContent = 'Логин определяет профиль и статистику действий на доске.';
      } else if (els.identitySave?.parentElement) {
        els.identitySave.insertAdjacentHTML(
          'beforebegin',
          '<div class="log-row__meta" id="identityMeta">Логин определяет профиль и статистику действий на доске.</div>'
        );
        els.identityMeta = document.getElementById('identityMeta');
      }
      if (els.identityMeta) {
        els.identityMeta.setAttribute('role', 'status');
        els.identityMeta.setAttribute('aria-live', 'polite');
      }
      if (els.identitySave) els.identitySave.textContent = 'ВОЙТИ';
    }

    function setOperatorLoginFeedback(message = 'Логин определяет профиль и статистику действий на доске.', { tone = 'normal' } = {}) {
      if (!els.identityMeta) return;
      els.identityMeta.textContent = String(message || '').trim() || 'Логин определяет профиль и статистику действий на доске.';
      els.identityMeta.dataset.tone = tone;
    }

    function setOperatorLoginBusy(isBusy) {
      const busy = Boolean(isBusy);
      if (els.identitySave) {
        els.identitySave.disabled = busy;
        els.identitySave.textContent = busy ? 'ВХОД...' : 'ВОЙТИ';
      }
      if (els.identityInput) els.identityInput.disabled = busy;
      if (els.identityPassword) els.identityPassword.disabled = busy;
    }

    function setOperatorSessionToken(token, { persist = true } = {}) {
      const normalized = String(token || '').trim();
      state.operatorSessionToken = normalized;
      if (persist) {
        if (normalized) localStorage.setItem(OPERATOR_SESSION_STORAGE_KEY, normalized);
        else localStorage.removeItem(OPERATOR_SESSION_STORAGE_KEY);
      }
      return normalized;
    }

    function closeOperatorLoginModal() {
      setOperatorLoginGateOpen(false);
      els.identityModal.classList.remove('is-open');
    }

    function openOperatorLoginModal() {
      const wasOpen = els.identityModal?.classList.contains('is-open');
      setOperatorLoginGateOpen(true);
      els.identityModal.classList.add('is-open');
      if (wasOpen) return;
      els.identityInput.value = '';
      if (els.identityPassword) els.identityPassword.value = '';
      setOperatorLoginBusy(false);
      setOperatorLoginFeedback();
      requestAnimationFrame(() => els.identityInput.focus());
    }

    function updateOperatorButton() {
      if (!state.actor) {
        els.operatorButton.textContent = 'ОПЕРАТОР';
        renderMobileStatus();
        return;
      }
      const rolePrefix = state.operatorProfile?.user?.is_admin ? 'АДМИН' : 'ОПЕРАТОР';
      els.operatorButton.textContent = rolePrefix + ': ' + state.actor;
      renderMobileStatus();
    }

    function resetViewerScopedState() {
      state.viewerStateGeneration += 1;
      state.operatorProfileRequest?.controller.abort();
      state.cashboxMoneyRequest?.release();
      state.stickyMutationRequest?.release?.();
      resetClientMutationControls();
      state.clientProfileSaveCheckpoint = null;
      state.clientProfileUncertainEffects.clear();
      state.clientVehicleMutationCheckpoint = null;
      clearBoardSearchState({ keepCache: false });
      clearDisplayDashboardImageDrafts();
      if (typeof resetBoardModules === 'function') resetBoardModules();
      for (const key of [
        'inventorySearchTimer', 'mobileInventorySearchTimer', 'mobileArchiveSearchTimer',
        'repairOrdersLoadTimer',
      ]) {
        if (state[key]) window.clearTimeout(state[key]);
        state[key] = null;
      }
      state.mobileCardContextGeneration = (state.mobileCardContextGeneration || 0) + 1;
      state.mobileRepairOrderContextGeneration = (state.mobileRepairOrderContextGeneration || 0) + 1;
      state.repairOrderContextGeneration = (state.repairOrderContextGeneration || 0) + 1;
      state.displayDashboardContextGeneration = (state.displayDashboardContextGeneration || 0) + 1;
      state.stickyEditorGeneration = (state.stickyEditorGeneration || 0) + 1;
      state.repairOrdersRequestSeq = (state.repairOrdersRequestSeq || 0) + 1;
      state.sharedFilesRequestSeq = (state.sharedFilesRequestSeq || 0) + 1;
      state.gptWallRequestSeq = (state.gptWallRequestSeq || 0) + 1;
      state.operatorAdminRequestSeq = (state.operatorAdminRequestSeq || 0) + 1;
      const viewerModalKeys = new Set([
        'card', 'card-client-create', 'archive', 'repair-orders', 'repair-order', 'repair-order-payments',
        'clients', 'shared-files', 'cashboxes', 'inventory', 'cashbox-journal', 'cashbox-transfer',
        'employees', 'employeeSalary', 'employee-salary-reconciliation-period',
        'wall', 'settings', 'display-dashboard-message', 'sticky',
      ]);
      for (const key of [
        'cardModal', 'cardClientCreateModal', 'archiveModal', 'repairOrdersModal', 'repairOrderModal',
        'repairOrderPaymentsModal', 'clientsModal', 'sharedFilesModal', 'cashboxesModal', 'inventoryModal',
        'cashboxJournalModal', 'cashboxTransferModal', 'employeesModal', 'employeeSalaryModal',
        'employeeSalaryReconciliationPeriodModal', 'gptWallModal',
        'boardSettingsModal', 'displayDashboardMessageModal', 'stickyModal',
      ]) {
        els[key]?.classList?.remove('is-open');
      }
      state.modalStack = (Array.isArray(state.modalStack) ? state.modalStack : [])
        .filter((entry) => !viewerModalKeys.has(String(entry?.key || '').trim()));
      if (els.displayDashboardMessageEditor) els.displayDashboardMessageEditor.innerHTML = '';
      if (els.displayDashboardMessageMeta) els.displayDashboardMessageMeta.textContent = '';
      Object.assign(state, {
        inventoryRequests: null, inventoryItems: [], inventoryLoaded: false, inventoryQuery: '',
        inventoryActiveId: '', inventoryView: 'positions', inventoryStockFilter: 'all',
        inventoryMovements: [], inventoryMovementsLoaded: false, inventoryMovementsLoading: false,
        inventorySaving: false, inventoryMaterialSaving: false, repairOrderInventoryOpen: false,
        repairOrderInventoryQuery: '', repairOrderInventorySelectedId: '', repairOrderInventoryRowIndex: '',
        cashboxJournalData: null, cashJournalOpenRequest: null, cashJournalDownloadRequest: null,
        cardSaveRequest: null, cardSaveInFlight: false, cardSavePromise: null, cardPersistCheckpoint: null,
        cardFilesMutationRequest: null,
        cardJournalRequest: null,
        cardEnrichmentRequest: null, agentTaskContext: null,
        agentTaskId: '', agentSyncedTaskId: '', cardClientMutationRequest: null,
        cardTimerRequest: null, cardTimerSaving: false, operatorLoginRequest: null,
        displayDashboardMessage: null, displayDashboardMessageSaving: false,
        displayDashboardOpenRequest: null, displayDashboardSaveRequest: null,
        displayDashboardSelectionRange: null,
        stickyMutationRequest: null, stickyDraft: null,
        operatorUsers: [], operatorPermissionEditorUsername: '', operatorEmployeeBindingUser: '',
        operatorProfileRequest: null, operatorProfileRefreshAttemptAt: 0, operatorProfileDenials: new Set(),
        mobileCardOpenRequest: null, mobileCardSaveRequest: null, mobileCardFilesRequest: null,
        mobileCardCreateAttempt: null,
        mobileCardJournalRequest: null, mobileCardCreating: false, mobileCardLoading: false,
        mobileCardSaving: false, mobileCardFilesBusy: false, mobileCardDraftBaseline: '', mobileCardWriteVerificationPending: new Set(),
        mobileView: 'board', mobileMorePanel: '', mobileMorePanelIntent: null,
        mobileMoreLoaded: false, mobileMoreLoading: false,
        mobileMoreRequest: null, mobileMoreError: '',
        mobileArchiveLoading: false, mobileArchiveRestoreRequest: null,
        archiveMutationRequest: null,
        mobileSharedFilesLoading: false, mobileSharedFilesRequest: null, mobileSharedFileRenamingId: '',
        mobileRepairOrderOpenRequest: null, mobileRepairOrderSaveRequest: null,
        mobileRepairOrderConflictMessage: '',
        mobileRepairOrderCardId: '', mobileRepairOrderCard: null, mobileRepairOrderDraftBaseline: '',
        mobileRepairOrderTab: 'client', mobileRepairOrderLoading: false, mobileRepairOrderSaving: false,
        repairOrderMutationRequest: null, repairOrderSaveInFlight: false, repairOrderSavePromise: null,
        repairOrderOpenRequest: null, repairOrderPaymentCashboxesRequest: null,
        repairOrderLoading: false, repairOrderWriteReady: false, repairOrderConflictMessage: '',
        repairOrderPaymentVerificationPending: '',
        repairOrderWriteVerificationPending: '',
        repairOrdersFilter: 'open', repairOrdersQuery: '', repairOrdersRemoteQuery: '',
        repairOrdersSearchField: 'summary',
        repairOrdersSortBy: 'number', repairOrdersSortDir: 'desc',
        repairOrdersItems: [], repairOrdersMetaState: null, repairOrdersLoadError: false, repairOrdersSearchLoading: false,
        sharedFiles: [], sharedFilesActiveId: '', sharedFilesStorage: null,
        sharedFilesClipboardId: '', sharedFilesContextPoint: null, sharedFilesDrag: null,
        sharedFilesMutationRequest: null,
        sharedFilesPasteCheckpoint: null,
        clientMutationRequest: null,
        gptWall: null, gptWallView: 'board_content',
      });
      resetOperatorAdminViewerState();
      if (els.saveCardButton) els.saveCardButton.disabled = false;
      for (const key of [
        'inventorySearchInput', 'mobileInventorySearchInput', 'repairOrderInventorySearchInput',
        'repairOrdersSearchInput', 'mobileArchiveSearchInput', 'mobileSharedFilesInput', 'sharedFilesInput',
        'inventoryNameInput', 'inventoryCatalogInput', 'inventoryQuantityInput', 'inventoryCostPriceInput',
        'inventorySalePriceInput', 'inventoryReplenishQuantityInput', 'mobileInventoryNameInput',
        'mobileInventoryCatalogInput', 'mobileInventoryQuantityInput', 'mobileInventoryCostPriceInput',
        'mobileInventorySalePriceInput', 'mobileInventoryReplenishQuantityInput',
      ]) if (els[key]) els[key].value = '';
      for (const key of [
        'inventoryTableBody', 'inventoryMovementsBody', 'mobileInventoryItemsList', 'mobileInventoryRecentMovements',
        'repairOrderInventoryResults', 'repairOrderInventorySelected', 'inventoryStatusLine',
        'mobileInventoryStatusLine', 'repairOrderInventoryStatus', 'cashboxJournalText',
        'repairOrdersList', 'repairOrdersMeta', 'mobileRepairOrdersList',
        'mobileArchiveList', 'mobileArchiveMeta', 'mobileSharedFilesList', 'mobileSharedFilesMeta',
        'sharedFilesDesktop', 'sharedFilesMeta', 'gptWallText', 'gptWallMeta',
        'adminUsersList',
      ]) if (els[key]) els[key].textContent = '';
      if (els.sharedFilesContextMenu) els.sharedFilesContextMenu.hidden = true;
      state.clientsRequestSeq = (state.clientsRequestSeq || 0) + 1;
      state.clientsProfileRequestSeq = (state.clientsProfileRequestSeq || 0) + 1;
      state.clientsProfileSelectionRequest = null;
      if (state.clientsSearchTimer) window.clearTimeout(state.clientsSearchTimer);
      if (state.mobileClientsSearchTimer) window.clearTimeout(state.mobileClientsSearchTimer);
      state.clientsSearchTimer = null;
      state.mobileClientsSearchTimer = null;
      state.clients = [];
      state.clientsLoaded = false;
      state.clientsLoadError = false;
      state.clientsQuery = '';
      state.clientsActiveId = '';
      state.clientsActiveProfile = null;
      state.clientsMetaState = null;
      state.clientsConfirmedListMeta = null;
      state.clientsDraftBaseline = '';
      state.clientsDraftRevision = null;
      state.clientVehicleEditor = null;
      state.mobileClientsLoading = false;
      state.mobileClientProfileLoading = false;
      hideClientSuggestions();
      if (els.clientsSearchInput) els.clientsSearchInput.value = '';
      if (els.mobileClientsSearchInput) els.mobileClientsSearchInput.value = '';
      if (typeof renderClientProfileEmptyState === 'function') renderClientProfileEmptyState();
      state.personalBoardPreferences = null;
      state.personalBoardPreferencesRevision += 1;
      state.extraBoardColumnSettingsOpen = false;
      state.extraBoardColumnSaving = false;
      state.snapshot = null;
      state.lastSnapshotRevision = '';
      state.refreshInFlight = null;
      state.snapshotRevisionRequest = null;
      state.snapshotWatchSupported = null;
      state.boardMoveQueue = null;
      state.boardMoveRequest = null;
      state.archiveCards = [];
      state.archiveQuery = '';
      state.archiveLoaded = false;
      state.archiveLoading = null;
      clearEmployeesCashboxesModuleState();
      state.fullCardCache.clear();
      state.cardFetchInFlight.clear();
      state.cardSeenSuppressions.clear();
      state.unreadHoverTimers.forEach((timerId) => window.clearTimeout(timerId));
      state.unreadHoverTimers.clear();
      state.unreadSeenDeferredTimers.forEach((timerId) => window.clearTimeout(timerId));
      state.unreadSeenDeferredTimers.clear();
      state.unreadSeenInFlight.clear();
      clearCardOpenSideEffectTimer();
      state.activeCard = null;
      state.activeCardIsFull = false;
      state.editingId = null;
      resetCardModalState();
      for (const key of ['cardVehicle', 'cardTitle', 'cardDescription', 'tagInput']) {
        if (els[key]) els[key].value = '';
      }
      els.cardDescriptionEditor?.replaceChildren();
      els.vehicleProfileFields?.querySelectorAll('input, textarea, select').forEach((field) => { field.value = ''; });
      els.cardClientCreateModal?.querySelectorAll('input, textarea, select').forEach((field) => { field.value = ''; });
      for (const key of ['fileList', 'logList', 'tagList', 'tagSuggestions', 'clientSuggestions']) {
        if (els[key]) els[key].textContent = '';
      }
      if (els.cardModalTitle) els.cardModalTitle.textContent = 'РАБОЧАЯ КАРТОЧКА';
      state.mobileCard = null;
      state.mobileCardId = '';
      state.mobileCardTab = 'overview';
      state.mobileCardJournalPayload = null;
      state.mobileCardJournalLoadedFor = '';
      state.mobileCardJournalLimit = CARD_JOURNAL_INITIAL_LIMIT;
      state.mobileCardJournalLoading = false;
      if (typeof clearMobileCardDetailDom === 'function') clearMobileCardDetailDom();
      if (typeof clearMobileRepairOrderDetailDom === 'function') clearMobileRepairOrderDetailDom();
      state.cardHydrationSeq += 1;
      state.boardViewportPrimed = false;
      els.board?.replaceChildren();
      if (els.mobileBoardColumns) els.mobileBoardColumns.textContent = 'ДОСКА ЗАГРУЖАЕТСЯ...';
    }

    function clearOperatorSession({ openLogin = false, preserveStatus = false } = {}) {
      resetViewerScopedState();
      state.actor = '';
      state.operatorProfile = null;
      syncEmployeesCashboxesAccessUi({ clearCachedData: true });
      state.personalBoardPreferences = null;
      state.extraBoardColumnSettingsOpen = false;
      state.extraBoardColumnSaving = false;
      state.operatorUsers = [];
      setOperatorSessionToken('');
      applyBoardScalePreference({ fallbackValue: 1, syncInput: true, persistFallback: false });
      updateOperatorButton();
      closeOperatorEmployeeBinding();
      popModal('operator-profile', { skipFocus: true });
      popModal('operator-admin', { skipFocus: true });
      if (!preserveStatus) setStatus('Нужен вход оператора.', true);
      if (openLogin) openOperatorLoginModal();
    }

    function requireOperatorSession() {
      if (state.operatorSessionToken && state.actor) return true;
      openOperatorLoginModal();
      setStatus('Нужен вход оператора.', true);
      return false;
    }

    function captureViewerRequestContext() {
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      return {
        actorName: state.actor,
        apiToken: state.apiToken,
        operatorSessionToken,
        viewerStateGeneration,
        isCurrent: () => state.viewerStateGeneration === viewerStateGeneration
          && state.operatorSessionToken === operatorSessionToken,
      };
    }

    function operatorHasPermission(permission) {
      const normalized = String(permission || '').trim();
      const permissions = Array.isArray(state.operatorProfile?.user?.permissions)
        ? state.operatorProfile.user.permissions
        : [];
      return Boolean(normalized && permissions.includes(normalized));
    }

    function revokeOperatorPermission(permission) {
      if (![EMPLOYEES_CASHBOXES_ACCESS_PERMISSION, EMPLOYEES_READ_ACCESS_PERMISSION,
        SALARY_BALANCE_RESET_PERMISSION].includes(permission)) return false;
      const newEvidence = !state.operatorProfileDenials.has(permission);
      state.operatorProfileDenials.add(permission);
      const profile = state.operatorProfile;
      const grants = profile?.user?.permissions;
      if (!Array.isArray(grants)) return newEvidence;
      // The server grants employee reads through either the read or the management permission.
      const permissions = grants.filter((item) => item !== permission
        && !(permission === EMPLOYEES_READ_ACCESS_PERMISSION && item === EMPLOYEES_CASHBOXES_ACCESS_PERMISSION));
      if (permissions.length === grants.length) return newEvidence;
      state.operatorProfile = {
        ...profile,
        user: { ...profile.user, permissions },
      };
      syncEmployeesCashboxesAccessUi();
      return true;
    }

    function operatorCanAccessEmployeesCashboxes() {
      return operatorHasPermission(EMPLOYEES_CASHBOXES_ACCESS_PERMISSION);
    }

    function operatorCanViewEmployees() {
      return operatorCanAccessEmployeesCashboxes()
        || operatorHasPermission(EMPLOYEES_READ_ACCESS_PERMISSION);
    }

    function operatorHasEmployeesReadOnlyAccess() {
      return operatorCanViewEmployees() && !operatorCanAccessEmployeesCashboxes();
    }

    function operatorCanResetSalaryBalance() {
      return operatorCanAccessEmployeesCashboxes()
        && operatorHasPermission(SALARY_BALANCE_RESET_PERMISSION);
    }

    function requireEmployeesViewAccess() {
      if (operatorCanViewEmployees()) return true;
      if (!state.operatorSessionToken || !state.actor) {
        requireOperatorSession();
      } else {
        setStatus('НЕТ ПРАВА НА РАЗДЕЛ «СОТРУДНИКИ».', true);
      }
      return false;
    }

    function requireEmployeesCashboxesAccess() {
      if (operatorCanAccessEmployeesCashboxes()) return true;
      if (!state.operatorSessionToken || !state.actor) {
        requireOperatorSession();
      } else {
        setStatus('НЕТ ПРАВА НА РАЗДЕЛЫ «СОТРУДНИКИ» И «КАССЫ».', true);
      }
      return false;
    }

    function syncEmployeesCashboxesEntry(element, canAccess) {
      if (!element) return;
      element.classList?.toggle('hidden', !canAccess);
      if ('disabled' in element) element.disabled = !canAccess;
      if (canAccess) element.removeAttribute?.('aria-hidden');
      else element.setAttribute?.('aria-hidden', 'true');
    }

    function clearEmployeesCashboxesModuleState() {
      for (const key of [
        'employeeSalaryActionConfirmButton', 'employeeSalaryAdvanceConfirmButton',
        'employeeShiftAccrualConfirmButton', 'employeeSaveButton', 'employeeDeleteButton',
      ]) {
        if (els[key]) els[key].disabled = false;
      }
      if (typeof abortCashboxesLoad === 'function') abortCashboxesLoad();
      if (typeof clearCashboxNotificationHighlights === 'function') clearCashboxNotificationHighlights();
      state.cashboxes = [];
      state.cashboxesLoaded = false;
      state.cashboxesReferencesOnly = false;
      state.activeCashboxId = '';
      state.activeCashbox = null;
      state.cashboxNotification = null;
      state.cashboxNotificationRevision += 1;
      state.cashboxNotificationRefreshPromise = null;
      state.cashboxNotificationSeenPromise = null;
      state.cashboxJournalData = null;
      state.cashboxCancelTransactionId = '';
      state.cashboxTransferDraft = { sourceId: '', targetId: '', amount: '', note: '' };
      state.mobileCashboxAction = '';
      state.employeesWorkspaceLoadGeneration += 1;
      state.employees = [];
      state.employeesLoadedMonth = '';
      state.employeesReferencePromise = null;
      state.employeeNames = null;
      state.employeeNamesLoadedMonth = '';
      state.employeeNamesPromise = null;
      state.activeEmployeeId = '';
      state.employeeCreateMode = false;
      state.employeesReportDetailsOpen = false;
      state.employeeFormBaseline = null;
      state.employeeFormRevision = null;
      if (els.employeeProfileConflict) els.employeeProfileConflict.hidden = true;
      state.payrollMonth = '';
      state.payrollReport = null;
      state.payrollReportMonth = '';
      state.payrollDetailRowsIndexSource = null;
      state.payrollDetailRowsIndex = null;
      state.activeEmployeeSalaryId = '';
      state.activeEmployeeSalaryReconciliationReportId = '';
      state.employeeSalarySheet = null;
      state.employeeSalaryActionKind = '';
      state.employeeSalaryActionDraft = '';
      state.employeeSalaryAdvanceOpen = false;
      state.employeeSalaryAdvanceDraft = '';
      state.employeeSalaryAdvanceNoteDraft = '';
      state.employeeSalaryCashboxId = '';
      state.employeeSalaryResetPending = false;
      state.employeeSalaryResetIntent = null;
      state.employeeMoneyMutationOperation = null;
      state.employeeEditOperation = null;
      state.employeeShiftAccrualOpen = false;
      state.employeeShiftAccrualDraft = '';
      state.mobileEmployeesLoading = false;
      state.mobileMoreLoaded = false;
      if (els.cashboxesList) els.cashboxesList.textContent = '';
      if (els.cashboxTransactions) els.cashboxTransactions.textContent = '';
      if (els.cashboxJournalText) els.cashboxJournalText.textContent = '';
      if (els.mobileCashboxList) els.mobileCashboxList.textContent = '';
      if (els.mobileCashboxDetail) els.mobileCashboxDetail.textContent = '';
      if (els.employeesList) els.employeesList.textContent = '';
      if (els.employeesDetailTable) els.employeesDetailTable.textContent = '';
      if (els.mobileEmployeesList) els.mobileEmployeesList.textContent = '';
      if (els.mobileEmployeeDetail) els.mobileEmployeeDetail.textContent = '';
      if (typeof renderCashboxNotificationIndicator === 'function') renderCashboxNotificationIndicator();
    }

    function syncEmployeesCashboxesAccessUi({ clearCachedData = false } = {}) {
      const canAccessEmployeesCashboxes = operatorCanAccessEmployeesCashboxes();
      const canViewEmployees = operatorCanViewEmployees();
      const canResetSalaryBalance = operatorCanResetSalaryBalance();
      const previousEmployeesCashboxesAccess = Boolean(state.employeesCashboxesAccess);
      const previousEmployeesReadAccess = Boolean(state.employeesReadAccess);
      const accessChanged = previousEmployeesCashboxesAccess !== canAccessEmployeesCashboxes
        || previousEmployeesReadAccess !== canViewEmployees;
      if (accessChanged || clearCachedData) state.employeesCashboxesAccessRevision += 1;
      state.employeesCashboxesAccess = canAccessEmployeesCashboxes;
      state.employeesReadAccess = canViewEmployees;

      if (!canResetSalaryBalance) {
        state.employeeSalaryResetPending = false;
        state.employeeSalaryResetIntent = null;
      }

      if (!canAccessEmployeesCashboxes) {
        if (typeof closeRepairOrderWorkSalaryPopover === 'function') {
          closeRepairOrderWorkSalaryPopover();
        }
        if (typeof closeModalAndChildren === 'function') {
          closeModalAndChildren('cashboxes');
          if (previousEmployeesCashboxesAccess) closeModalAndChildren('employees');
        }
        if (state.mobileView === 'cashboxes') state.mobileView = 'board';
      }
      if (!canViewEmployees) {
        if (typeof closeModalAndChildren === 'function') closeModalAndChildren('employees');
        if (state.mobileMorePanel === 'employees') state.mobileMorePanel = '';
      }
      if (clearCachedData || accessChanged) clearEmployeesCashboxesModuleState();

      const cashboxEntries = [els.cashboxesButton];
      const employeeEntries = [els.employeesButton];
      const mobileCashboxEntries = els.mobileAppShell?.querySelectorAll?.('[data-mobile-view="cashboxes"]') || [];
      const mobileEmployeeEntries = els.mobileAppShell?.querySelectorAll?.('[data-mobile-open="employees"]') || [];
      mobileCashboxEntries.forEach((element) => cashboxEntries.push(element));
      mobileEmployeeEntries.forEach((element) => employeeEntries.push(element));
      cashboxEntries.forEach((element) => syncEmployeesCashboxesEntry(element, canAccessEmployeesCashboxes));
      employeeEntries.forEach((element) => syncEmployeesCashboxesEntry(element, canViewEmployees));
      if (els.mobileEmployeesPanel && !canViewEmployees) els.mobileEmployeesPanel.hidden = true;
      if (typeof syncEmployeesReadOnlyWorkspaceUi === 'function') syncEmployeesReadOnlyWorkspaceUi();
      if (typeof renderMobileMoreModules === 'function') renderMobileMoreModules();
      if (typeof renderMobileShell === 'function') renderMobileShell({ skipRepairOrderList: !accessChanged && !clearCachedData });
    }

    function operatorStatHtml(label, value) {
      return '<div class="operator-stat"><div class="operator-stat__label">' + escapeHtml(label) + '</div><div class="operator-stat__value">' + escapeHtml(value) + '</div></div>';
    }

    function renderOperatorActivity(actions) {
      els.operatorActivityList.innerHTML = actions.length
        ? actions.map((item) => '<div class="log-row">' + escapeHtml([formatDate(item.timestamp), item.message].join(' | ')) + '</div>').join('')
        : '<div class="log-row__meta">ДЕЙСТВИЙ ПОКА НЕТ.</div>';
    }

    function renderOperatorProfile(data, { openModal = false, preservePersonalBoardPreferences = false } = {}) {
      const previousCashboxAccess = state.employeesCashboxesAccess;
      const previousBoardPreferences = JSON.stringify(personalBoardPreferences());
      const preservedPreferences = preservePersonalBoardPreferences
        ? personalBoardPreferences()
        : null;
      const profile = preservePersonalBoardPreferences && data && typeof data === 'object'
        ? { ...data, board_preferences: preservedPreferences }
        : data;
      state.operatorProfile = profile;
      state.operatorProfileDenials = new Set();
      if (!preservePersonalBoardPreferences) applyPersonalBoardPreferences(profile?.board_preferences);
      state.actor = profile?.user?.username || '';
      setOperatorSessionToken(profile?.session?.token || state.operatorSessionToken);
      applyBoardScalePreference({ fallbackValue: state.snapshot?.settings?.board_scale ?? state.boardScale ?? 1, syncInput: true, persistFallback: true });
      updateOperatorButton();
      syncEmployeesCashboxesAccessUi();
      syncExtraBoardColumnSettingsForm();
      if (state.snapshot && previousBoardPreferences !== JSON.stringify(personalBoardPreferences())) renderBoard();
      els.operatorProfileMeta.textContent =
        'ПОЛЬЗОВАТЕЛЬ: ' + (profile?.user?.username || '-') +
        ' | РОЛЬ: ' + (profile?.user?.is_admin ? 'АДМИНИСТРАТОР' : 'ОПЕРАТОР') +
        ' | ОБНОВЛЕНО: ' + formatDate(profile?.user?.updated_at);
      if (profile?.stats) {
        const stats = profile.stats;
        els.operatorStatsGrid.innerHTML = [
          operatorStatHtml('ОТКРЫТО КАРТОЧЕК', stats.cards_opened ?? 0),
          operatorStatHtml('СОЗДАНО', stats.cards_created ?? 0),
          operatorStatHtml('ЗАКРЫТО', stats.cards_archived ?? 0),
          operatorStatHtml('ПЕРЕМЕЩЕНИЙ', stats.card_moves ?? 0),
        ].join('');
        renderOperatorActivity(profile?.recent_actions || []);
      }
      els.operatorAdminButton.classList.toggle('hidden', !profile?.user?.is_admin);
      els.operatorProfileModal?.setAttribute('aria-busy', 'false');
      if (els.employeeSalaryModal?.classList.contains('is-open')) renderEmployeeSalaryModal();
      closeOperatorLoginModal();
      if (!previousCashboxAccess && state.employeesCashboxesAccess) void refreshCashboxNotification();
      if (openModal) pushModal('operator-profile', els.operatorProfileModal);
    }

    async function loadOperatorProfile({ fresh = false, afterChange = false, boardOnly = false } = {}) {
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      if (!operatorSessionToken) return null;
      const isCurrent = () => viewerStateGeneration === state.viewerStateGeneration
        && operatorSessionToken === state.operatorSessionToken;
      const pending = state.operatorProfileRequest;
      const replacesPending = pending?.isCurrent();
      // Opening the profile needs its activity even if a board poll is in flight.
      if (replacesPending && (boardOnly || !pending.boardOnly)
        && (!fresh || (pending.fresh && !afterChange))) return pending.promise;
      const personalBoardPreferencesRevision = state.personalBoardPreferencesRevision;
      const request = { isCurrent, fresh, boardOnly, controller: new AbortController(), replacement: null };
      state.operatorProfileRefreshAttemptAt = Date.now();
      state.operatorProfileRequest = request;
      request.promise = api(boardOnly ? '/api/get_operator_profile?view=board' : '/api/get_operator_profile', {
        retryRead: false, readController: request.controller,
      }).then((data) => {
        if (request.replacement) return request.replacement;
        if (!isCurrent()) return null;
        renderOperatorProfile(data, {
          preservePersonalBoardPreferences:
            personalBoardPreferencesRevision !== state.personalBoardPreferencesRevision,
        });
        return data;
      }, (error) => {
        if (request.replacement) return request.replacement;
        if (isCurrent()) throw error;
        return null;
      }).finally(() => {
        if (state.operatorProfileRequest === request) state.operatorProfileRequest = null;
      });
      if (replacesPending) {
        pending.replacement = request.promise;
        pending.controller.abort();
      }
      return request.promise;
    }

    function refreshOperatorProfileIfDue({ force = false } = {}) {
      if (!state.operatorSessionToken || document.hidden) return null;
      // Polling must not replace an in-flight board bootstrap with a full profile.
      const pending = state.operatorProfileRequest;
      if (pending?.isCurrent()) return pending.promise.catch(() => null);
      if (!force && state.operatorProfile && Date.now() - state.operatorProfileRefreshAttemptAt < 30000) return null;
      const boardOnly = Boolean(state.operatorProfile) && !isModalOpen('operator-profile');
      return loadOperatorProfile({ boardOnly }).catch(() => null);
    }

    function refreshOperatorProfileAfterPermissionMismatch(requestSessionToken, requestPath = '', afterChange = false) {
      const normalizedPath = String(requestPath || '').split('?')[0];
      if (
        !requestSessionToken
        || requestSessionToken !== state.operatorSessionToken
        || normalizedPath === '/api/get_operator_profile'
      ) return null;
      return loadOperatorProfile({ fresh: true, afterChange }).catch(() => null);
    }

    async function openOperatorWorkspace() {
      if (!state.operatorSessionToken) {
        openOperatorLoginModal();
        return;
      }
      if (isModalOpen('operator-profile')) return;
      const viewer = captureViewerRequestContext();
      els.operatorProfileModal.setAttribute('aria-busy', 'true');
      els.operatorProfileMeta.textContent = 'ЗАГРУЗКА ПРОФИЛЯ...';
      els.operatorStatsGrid.replaceChildren();
      els.operatorActivityList.replaceChildren();
      els.operatorAdminButton.classList.add('hidden');
      pushModal('operator-profile', els.operatorProfileModal);
      const entry = state.modalStack.at(-1);
      try {
        await loadOperatorProfile();
      } catch (error) {
        if (viewer.isCurrent() && state.modalStack.includes(entry)) {
          els.operatorProfileModal.setAttribute('aria-busy', 'false');
          els.operatorProfileMeta.textContent = error.message;
        }
      }
    }

    async function loginOperator() {
      if (state.operatorLoginRequest) return;
      const username = String(els.identityInput?.value || '').trim();
      const password = String(els.identityPassword?.value || '');
      if (!username || !password) {
        setOperatorLoginFeedback('Введите логин и пароль.', { tone: 'error' });
        if (!username) els.identityInput?.focus();
        else els.identityPassword?.focus();
        return;
      }
      const request = {};
      const viewerStateGeneration = state.viewerStateGeneration;
      state.operatorLoginRequest = request;
      const isCurrent = () => state.operatorLoginRequest === request
        && state.viewerStateGeneration === viewerStateGeneration;
      setOperatorLoginBusy(true);
      setOperatorLoginFeedback('Проверяю вход...');
      try {
        const data = await api('/api/login_operator', {
          method: 'POST',
          body: {
            username,
            password,
          },
        });
        if (!isCurrent()) return;
        state.operatorLoginRequest = null;
        resetViewerScopedState();
        state.operatorProfileRefreshAttemptAt = Date.now();
        renderOperatorProfile(data, { openModal: true });
        const viewer = captureViewerRequestContext();
        startSnapshotPolling();
        await refreshSnapshot(true);
        if (viewer.isCurrent() && state.snapshot) updateSnapshotStatusLine();
      } catch (error) {
        if (!isCurrent()) return;
        const message = error.message || 'Не удалось выполнить вход.';
        setOperatorLoginFeedback(message, { tone: 'error' });
        setStatus(message, true);
        if (els.identityPassword) {
          els.identityPassword.focus();
          els.identityPassword.select();
        }
      } finally {
        if (state.operatorLoginRequest === request) state.operatorLoginRequest = null;
        if (!state.operatorLoginRequest && els.identityModal?.classList.contains('is-open')) {
          setOperatorLoginBusy(false);
        }
      }
    }

    function handleIdentityCredentialInput() {
      if (els.identityMeta?.dataset.tone === 'error') setOperatorLoginFeedback();
    }

    function handleIdentityInputKeydown(event) {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      if (els.identityPassword) els.identityPassword.focus();
      else loginOperator();
    }

    function handleIdentityPasswordKeydown(event) {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      loginOperator();
    }

    async function logoutOperator() {
      const viewer = captureViewerRequestContext();
      try {
        if (viewer.operatorSessionToken) await api('/api/logout_operator', { method: 'POST', body: {} });
      } catch (_) {
      } finally {
        if (viewer.isCurrent()) clearOperatorSession({ openLogin: true, preserveStatus: true });
      }
    }

    // @include operator_admin_context.js

    function isOperatorEmployeeBindingOpen() {
      return Boolean(String(state.operatorEmployeeBindingUser || '').trim());
    }

    function syncOperatorAdminCloseButton() {
      if (!els.operatorAdminCloseButton) return;
      const isNested = isOperatorEmployeeBindingOpen();
      els.operatorAdminCloseButton.textContent = isNested ? 'НАЗАД' : 'ЗАКРЫТЬ';
      els.operatorAdminCloseButton.setAttribute(
        'aria-label',
        isNested ? 'Вернуться к пользователям' : 'Закрыть админ-панель',
      );
    }

    function closeOperatorAdminChildView() {
      if (isOperatorEmployeeBindingOpen()) {
        closeOperatorEmployeeBinding();
        return true;
      }
      return false;
    }

    function renderOperatorEmployeeBindingPanel() {
      let username = String(state.operatorEmployeeBindingUser || '').trim().toUpperCase();
      const user = (state.operatorUsers || []).find((item) => String(item?.username || '').trim().toUpperCase() === username);
      if (username && !user) {
        state.operatorEmployeeBindingUser = '';
        username = '';
      }
      const isOpen = Boolean(username && user);
      els.operatorUserEmployeeBindingPanel?.classList.toggle('hidden', !isOpen);
      els.operatorUserEditorPanel?.classList.toggle('hidden', isOpen);
      els.operatorUsersListPanel?.classList.toggle('hidden', isOpen);
      syncOperatorAdminCloseButton();
      syncOperatorEmployeeBindingMutationControls();
      if (!isOpen) return;
      if (els.operatorUserEmployeeBindingTitle) {
        els.operatorUserEmployeeBindingTitle.textContent = 'ПРИВЯЗКА СОТРУДНИКА / ' + username;
      }
      if (els.operatorUserEmployeeSelect) {
        els.operatorUserEmployeeSelect.innerHTML = operatorUserEmployeeOptionsHtml(user.employee_id, username);
        els.operatorUserEmployeeSelect.value = String(user.employee_id || '').trim();
      }
    }

    async function openOperatorEmployeeBinding(username) {
      const context = captureViewerRequestContext();
      const normalizedUsername = String(username || '').trim().toUpperCase();
      claimOperatorUserEditorIntent();
      const intentGeneration = claimOperatorBindingIntent();
      try {
        await loadEmployeesReference({ referencesOnly: true });
        if (
          !context.isCurrent()
          || state.operatorEmployeeBindingIntentGeneration !== intentGeneration
        ) return;
        state.operatorEmployeeBindingUser = normalizedUsername;
        renderOperatorEmployeeBindingPanel();
      } catch (error) {
        if (
          context.isCurrent()
          && state.operatorEmployeeBindingIntentGeneration === intentGeneration
        ) setStatus(error.message, true);
      }
    }

    function closeOperatorEmployeeBinding() {
      claimOperatorBindingIntent();
      state.operatorEmployeeBindingUser = '';
      renderOperatorEmployeeBindingPanel();
    }

    async function saveOperatorEmployeeBinding(employeeIdOverride = null) {
      const username = String(state.operatorEmployeeBindingUser || '').trim().toUpperCase();
      if (!username) return;
      const context = beginOperatorEmployeeBindingMutation(username);
      if (!context) return;
      const employeeId = employeeIdOverride === null
        ? String(els.operatorUserEmployeeSelect?.value || '').trim()
        : String(employeeIdOverride || '').trim();
      syncOperatorEmployeeBindingMutationControls();
      try {
        await persistOperatorEmployeeBinding({ username, employee_id: employeeId, source: 'ui' }, context);
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        finishOperatorEmployeeBindingMutation(context);
      }
    }

    function renderOperatorUsers(data) {
      const users = data?.users || [];
      state.operatorUsers = users;
      els.adminUsersList.innerHTML = users.length
        ? users.map((user) => {
            const stats = user.stats || {};
            const employeeLabel = operatorUserEmployeeLabel(user);
            const permissions = Array.isArray(user.permissions) ? user.permissions : [];
            const canAccessEmployeesCashboxes = permissions.includes(EMPLOYEES_CASHBOXES_ACCESS_PERMISSION);
            const canViewEmployees = canAccessEmployeesCashboxes
              || permissions.includes(EMPLOYEES_READ_ACCESS_PERMISSION);
            const canResetSalaryBalance = canAccessEmployeesCashboxes
              && permissions.includes(SALARY_BALANCE_RESET_PERMISSION);
            return '<div class="operator-user-row">' +
              '<div class="operator-user-row__head"><strong>' + escapeHtml(user.username) + '</strong><span class="operator-user-chip">' + escapeHtml(user.is_admin ? 'АДМИН' : 'ОПЕРАТОР') + '</span></div>' +
              '<div class="operator-user-row__stats">' +
                '<span class="operator-user-chip">ОТКРЫТО: ' + escapeHtml(stats.cards_opened ?? 0) + '</span>' +
                '<span class="operator-user-chip">ЗАКРЫТО: ' + escapeHtml(stats.cards_archived ?? 0) + '</span>' +
                '<span class="operator-user-chip">ПЕРЕМЕЩЕНИЙ: ' + escapeHtml(stats.card_moves ?? 0) + '</span>' +
                '<span class="operator-user-chip">' + escapeHtml(employeeLabel) + '</span>' +
                '<span class="operator-user-chip">СОТРУДНИКИ: ПРОСМОТР: ' + (canViewEmployees ? 'ДА' : 'НЕТ') + '</span>' +
                '<span class="operator-user-chip">СОТРУДНИКИ И КАССЫ: ' + (canAccessEmployeesCashboxes ? 'ДА' : 'НЕТ') + '</span>' +
                '<span class="operator-user-chip">ОБНУЛЕНИЕ БАЛАНСА: ' + (canResetSalaryBalance ? 'ДА' : 'НЕТ') + '</span>' +
              '</div>' +
              '<div class="operator-user-row__actions"><span class="log-row__meta">ОБНОВЛЕНО: ' + escapeHtml(formatDate(user.updated_at)) + ' | СТАТИСТИКА: 15 ДНЕЙ</span><div style="display:flex; gap:8px; flex-wrap:wrap;"><button class="btn" type="button" data-open-operator-report="' + escapeHtml(user.username) + '">СТАТИСТИКА</button><button class="btn btn--ghost" type="button" data-edit-operator-permissions="' + escapeHtml(user.username) + '">ПРАВА</button><button class="btn btn--ghost" type="button" data-bind-operator-employee="' + escapeHtml(user.username) + '">СОТРУДНИК</button><button class="btn btn--danger" type="button" data-delete-operator-user="' + escapeHtml(user.username) + '">УДАЛИТЬ</button></div></div>' +
            '</div>';
          }).join('')
        : '<div class="log-row__meta">ПОЛЬЗОВАТЕЛЕЙ ПОКА НЕТ.</div>';
      renderOperatorEmployeeBindingPanel();
      state.operatorDeleteRequest?.lock();
    }

    function editOperatorUserPermissions(username) {
      const userKey = String(username || '').trim().toUpperCase();
      const user = (state.operatorUsers || []).find(
        (item) => String(item?.username || '').trim().toUpperCase() === userKey
      );
      if (!user) return;
      closeOperatorEmployeeBinding();
      claimOperatorUserEditorIntent();
      state.operatorPermissionEditorUsername = userKey;
      state.operatorPermissionEditorPermissions = [...(user.permissions || [])];
      els.adminUserLogin.value = String(user.username || '');
      els.adminUserPassword.value = '';
      const permissions = Array.isArray(user.permissions) ? user.permissions : [];
      if (els.adminUserEmployeesCashboxesAccess) {
        els.adminUserEmployeesCashboxesAccess.checked = permissions.includes(EMPLOYEES_CASHBOXES_ACCESS_PERMISSION);
      }
      if (els.adminUserEmployeesReadAccess) {
        els.adminUserEmployeesReadAccess.checked = permissions.includes(EMPLOYEES_READ_ACCESS_PERMISSION);
      }
      if (els.adminUserSalaryBalanceReset) {
        els.adminUserSalaryBalanceReset.checked = permissions.includes(SALARY_BALANCE_RESET_PERMISSION);
      }
      syncOperatorAdminSalaryResetPermission();
      syncOperatorUserSaveControl();
      els.operatorUserEditorPanel?.scrollIntoView({ block: 'nearest' });
      els.adminUserPassword?.focus();
    }

    function syncOperatorAdminSalaryResetPermission() {
      if (!els.adminUserSalaryBalanceReset) return;
      const canAccessEmployeesCashboxes = Boolean(els.adminUserEmployeesCashboxesAccess?.checked);
      if (!canAccessEmployeesCashboxes) els.adminUserSalaryBalanceReset.checked = false;
      els.adminUserSalaryBalanceReset.disabled = !canAccessEmployeesCashboxes;
      els.adminUserSalaryBalanceReset.setAttribute(
        'aria-disabled',
        canAccessEmployeesCashboxes ? 'false' : 'true',
      );
      if (els.adminUserEmployeesReadAccess) {
        if (canAccessEmployeesCashboxes) els.adminUserEmployeesReadAccess.checked = false;
        els.adminUserEmployeesReadAccess.disabled = canAccessEmployeesCashboxes;
        els.adminUserEmployeesReadAccess.setAttribute(
          'aria-disabled',
          canAccessEmployeesCashboxes ? 'true' : 'false',
        );
      }
    }

    function bindOperatorAdminPermissionUi() {
      if (state.operatorAdminPermissionUiBound) return;
      els.adminUserEmployeesCashboxesAccess?.addEventListener(
        'change',
        () => {
          claimOperatorUserEditorIntent();
          syncOperatorAdminSalaryResetPermission();
        },
      );
      els.adminUserEmployeesReadAccess?.addEventListener('change', claimOperatorUserEditorIntent);
      els.adminUserSalaryBalanceReset?.addEventListener('change', claimOperatorUserEditorIntent);
      els.adminUserPassword?.addEventListener('input', claimOperatorUserEditorIntent);
      els.adminUserLogin?.addEventListener('input', syncOperatorAdminSalaryResetPermission);
      state.operatorAdminPermissionUiBound = true;
      syncOperatorAdminSalaryResetPermission();
    }

    function setOperatorAdminTab() {
      els.operatorAdminUsersPanel?.classList.toggle('hidden', false);
      els.operatorAdminUsersPanel?.classList.toggle('is-active', true);
      syncOperatorAdminCloseButton();
    }

    function closeOperatorAdminModal() {
      if (state.operatorDeleteRequest) return false;
      state.operatorAdminRequestSeq = (state.operatorAdminRequestSeq || 0) + 1;
      closeOperatorEmployeeBinding();
      clearOperatorUserEditor();
      popModal('operator-admin');
    }

    function openTextBlobWindow(text, fileName) {
      const blob = new Blob([String(text || '').trim() + '\n'], { type: 'text/plain;charset=utf-8' });
      withObjectUrl(blob, (objectUrl) => {
        const opened = window.open(objectUrl, '_blank', 'noopener');
        if (!opened) {
          const link = document.createElement('a');
          link.href = objectUrl;
          link.download = String(fileName || 'report.txt');
          document.body.appendChild(link);
          link.click();
          link.remove();
        }
      }, { revokeDelay: 60_000 });
    }

    const MODAL_KEY_BY_ID = {
      cardModal: 'card',
      cardClientCreateModal: 'card-client-create',
      archiveModal: 'archive',
      repairOrdersModal: 'repair-orders',
      clientsModal: 'clients',
      sharedFilesModal: 'shared-files',
      cashboxesModal: 'cashboxes',
      inventoryModal: 'inventory',
      cashboxJournalModal: 'cashbox-journal',
      cashboxTransferModal: 'cashbox-transfer',
      employeesModal: 'employees',
      employeeSalaryModal: 'employeeSalary',
      employeeSalaryReconciliationPeriodModal: 'employee-salary-reconciliation-period',
      gptWallModal: 'wall',
      boardSettingsModal: 'settings',
      displayDashboardMessageModal: 'display-dashboard-message',
      stickyModal: 'sticky',
      repairOrderModal: 'repair-order',
      repairOrderPaymentsModal: 'repair-order-payments',
      operatorProfileModal: 'operator-profile',
      operatorAdminModal: 'operator-admin',
    };

    function modalKeyForElement(modalEl) {
      const elementId = String(modalEl?.id || '').trim();
      return MODAL_KEY_BY_ID[elementId] || '';
    }

    function modalElementForKey(key) {
      const normalizedKey = String(key || '').trim();
      const byKey = {
        card: els.cardModal,
        'card-client-create': els.cardClientCreateModal,
        archive: els.archiveModal,
        'repair-orders': els.repairOrdersModal,
        clients: els.clientsModal,
        'shared-files': els.sharedFilesModal,
        cashboxes: els.cashboxesModal,
        inventory: els.inventoryModal,
        'cashbox-journal': els.cashboxJournalModal,
        'cashbox-transfer': els.cashboxTransferModal,
        employees: els.employeesModal,
        employeeSalary: els.employeeSalaryModal,
        'employee-salary-reconciliation-period': els.employeeSalaryReconciliationPeriodModal,
        wall: els.gptWallModal,
        settings: els.boardSettingsModal,
        'display-dashboard-message': els.displayDashboardMessageModal,
        sticky: els.stickyModal,
        'repair-order': els.repairOrderModal,
        'repair-order-payments': els.repairOrderPaymentsModal,
        'operator-profile': els.operatorProfileModal,
        'operator-admin': els.operatorAdminModal,
      };
      return byKey[normalizedKey] || null;
    }

    function modalOpenerSelector() {
      const active = document.activeElement;
      if (!(active instanceof HTMLElement)) return '';
      const id = String(active.id || '').trim();
      return id ? ('#' + CSS.escape(id)) : '';
    }

    function restoreModalFocus(entry) {
      const selector = String(entry?.openerSelector || '').trim();
      if (!selector) return;
      const target = document.querySelector(selector);
      if (target instanceof HTMLElement && document.contains(target)) {
        window.setTimeout(() => target.focus({ preventScroll: true }), 0);
      }
    }

    function pushModal(key, modalEl, options = {}) {
      const normalizedKey = String(key || modalKeyForElement(modalEl) || '').trim();
      if (!normalizedKey || !modalEl) return;
      const existing = Array.isArray(state.modalStack) ? state.modalStack : [];
      const parentKey = String(options.parentKey || existing[existing.length - 1]?.key || '').trim();
      if (normalizedKey === 'card') modalEl.classList.toggle('card-parent-employees', parentKey === 'employees');
      const openerSelector = String(options.openerSelector || modalOpenerSelector()
        || (normalizedKey === 'card' && parentKey === 'employees' ? '#employeesModal [data-close="employees"]' : '')).trim();
      state.modalStack = existing.filter((entry) => entry?.key !== normalizedKey);
      state.modalStack.push({
        key: normalizedKey,
        elementId: String(modalEl.id || '').trim(),
        parentKey,
        openerSelector,
        restore: options.restore || null,
      });
      modalEl.classList.add('is-open');
    }

    function resetDesktopClientsOnClose() {
      if (!state.mobileClientsLoading) {
        window.clearTimeout(state.clientsSearchTimer);
        state.clientsSearchTimer = null;
        if (!state.clientsLoaded || state.clientsMetaState) state.clientsRequestSeq = (state.clientsRequestSeq || 0) + 1;
      }
      if (!state.clientMutationRequest) state.clientsProfileRequestSeq = (state.clientsProfileRequestSeq || 0) + 1;
      state.mobileClientProfileLoading = false;
    }

    function popModal(key, options = {}) {
      const normalizedKey = String(key || '').trim();
      if (!normalizedKey) return;
      if (normalizedKey === 'clients' && !options.keepOpen) resetDesktopClientsOnClose();
      const stack = Array.isArray(state.modalStack) ? state.modalStack : [];
      const index = stack.findIndex((entry) => entry?.key === normalizedKey);
      const entry = index >= 0 ? stack[index] : null;
      if (index >= 0) {
        state.modalStack = stack.filter((_, itemIndex) => itemIndex !== index);
      }
      const modalEl = modalElementForKey(normalizedKey);
      if (!options.keepOpen) modalEl?.classList.remove('is-open');
      if (normalizedKey === 'card') modalEl?.classList.remove('card-parent-employees');
      if (!options.skipFocus) restoreModalFocus(entry);
      if (!options.keepOpen) resumeActiveBoardPoll();
    }

    function closeModalAndChildren(closeKey) {
      const normalizedKey = String(closeKey || '').trim();
      if (!normalizedKey) return false;
      if (normalizedKey === 'clients') resetDesktopClientsOnClose();
      const closingKeys = new Set([normalizedKey]);
      let changed = true;
      while (changed) {
        changed = false;
        (Array.isArray(state.modalStack) ? state.modalStack : []).forEach((entry) => {
          const key = String(entry?.key || '').trim();
          const parentKey = String(entry?.parentKey || '').trim();
          if (key && parentKey && closingKeys.has(parentKey) && !closingKeys.has(key)) {
            closingKeys.add(key);
            changed = true;
          }
        });
      }
      if (closingKeys.has('card-client-create') && state.cardClientCreateSaving) {
        state.cardClientCreateGeneration += 1;
        setCardClientCreateSaving(false);
      }
      state.modalStack = (Array.isArray(state.modalStack) ? state.modalStack : []).filter((entry) => {
        const key = String(entry?.key || '').trim();
        if (!closingKeys.has(key)) return true;
        modalElementForKey(key)?.classList.remove('is-open');
        return false;
      });
      modalElementForKey(normalizedKey)?.classList.remove('is-open');
      if (closingKeys.has('card')) els.cardModal?.classList?.remove('card-parent-employees');
      if (closingKeys.has('card') && state.cardOpeningShell) resetCardModalState();
      resumeActiveBoardPoll();
      return true;
    }

    function isModalOpen(key) {
      const normalizedKey = String(key || '').trim();
      return Boolean(
        (Array.isArray(state.modalStack) ? state.modalStack : []).some((entry) => entry?.key === normalizedKey)
        || modalElementForKey(normalizedKey)?.classList.contains('is-open')
      );
    }

    function closeTopModal() {
      const stack = (Array.isArray(state.modalStack) ? state.modalStack : [])
        .filter((entry) => modalElementForKey(entry?.key)?.classList.contains('is-open'));
      const top = stack[stack.length - 1] || null;
      if (!top?.key) return false;
      if (top.key === 'card' && (state.clientSuggestTimer || state.clientSuggestionRequests.size)) {
        hideClientSuggestions({ preserveSignature: true });
        return true;
      }
      closeNamedModal(top.key);
      return true;
    }

    function handleModalStackKeydown(event) {
      if (event.key !== 'Escape') return;
      if (event.defaultPrevented) return;
      if (els.repairOrderWorkSalaryPopover?.classList.contains('is-open')) {
        closeRepairOrderWorkSalaryPopover();
        event.preventDefault();
        event.stopPropagation();
        return;
      }
      if (!closeTopModal()) return;
      event.preventDefault();
      event.stopPropagation();
    }

    function maybeOpenModal(modalEl, openModal) {
      if (openModal && modalEl) pushModal(modalKeyForElement(modalEl), modalEl);
    }

    async function openArchiveModal() {
      await loadArchive(true);
    }

    function closeNamedModal(closeKey) {
      const key = String(closeKey || '').trim();
      if (state.cardClientCreateSaving) {
        let ancestor = 'card-client-create';
        const seen = new Set();
        while (ancestor && !seen.has(ancestor)) {
          if (ancestor === key) { setStatus('ДОЖДИТЕСЬ СОЗДАНИЯ КЛИЕНТА.', true); return false; }
          seen.add(ancestor);
          ancestor = (state.modalStack || []).find((entry) => entry?.key === ancestor)?.parentKey || '';
        }
      }
      if (state.operatorDeleteRequest && key === 'operator-admin') return false;
      if (state.cashboxMoneyRequest && ['cashboxes', 'cashbox-transfer'].includes(key)) return false;
      if ((state.employeeMoneyMutationOperation || state.employeeSalaryResetPending || state.employeeEditOperation) && ['employees', 'employeeSalary'].includes(key)) return false;
      const closeActions = {
        card: closeCardModal,
        'card-client-create': closeCardClientCreateModal,
        inventory: () => !state.inventorySaving,
        archive: () => {
          popModal('archive');
          state.archiveCards = [];
          state.archiveLoaded = false;
        },
        'repair-orders': () => {
          if (state.repairOrderParentLayer === 'repair-orders' && !closeRepairOrderModal()) return false;
          invalidateRepairOrdersRequests();
          if (state.repairOrdersLoadTimer) {
            window.clearTimeout(state.repairOrdersLoadTimer);
            state.repairOrdersLoadTimer = null;
          }
          if (state.repairOrdersSearchLoading) invalidateRepairOrdersListCache();
          popModal('repair-orders');
        },
        clients: () => {
          if (!closeRepairOrderModal()) return false;
          popModal('clients');
          return true;
        },
        'shared-files': () => {
          hideSharedFilesContextMenu();
          popModal('shared-files');
        },
        cashboxes: () => {
          abortCashboxesLoad();
          clearCashboxNotificationHighlights();
          closeCashboxTransferModal();
          closeCashJournalModal();
          popModal('cashboxes');
        },
        'cashbox-journal': closeCashJournalModal,
        'cashbox-transfer': closeCashboxTransferModal,
        employees: () => {
          if (!confirmDiscardEmployeeChanges()) return false;
          if (!closeRepairOrderModal()) return false;
          closeEmployeeSalaryModal();
          closeEmployeeSalaryReconciliationPeriodDialog();
          popModal('employees');
          return true;
        },
        employeeSalary: closeEmployeeSalaryModal,
        'employee-salary-reconciliation-period': closeEmployeeSalaryReconciliationPeriodDialog,
        wall: () => popModal('wall'),
        settings: () => {
          if (closeDisplayDashboardMessageEditor() === false) return false;
          popModal('settings');
        },
        'display-dashboard-message': closeDisplayDashboardMessageEditor,
        sticky: closeStickyModal,
        'repair-order': closeRepairOrderModal,
        'repair-order-payments': closeRepairOrderPaymentsModal,
        'operator-profile': () => popModal('operator-profile'),
        'operator-admin': () => {
          if (closeOperatorAdminChildView()) return false;
          closeOperatorAdminModal();
          return true;
        },
      };
      const closeAction = closeActions[key];
      const result = typeof closeAction === 'function' ? closeAction() : null;
      if (result === false) return false;
      closeModalAndChildren(key);
      return true;
    }

    async function loadModalData(path, { method = 'GET', body = null, openModal = false, modalEl = null, onSuccess, onError, isCurrent = () => true, reportError = true } = {}) {
      return perfMeasureAsync('loadModalData:' + String(path || '').split('?')[0], async () => {
        try {
          const request = { method };
          if (body !== null) request.body = body;
          const data = await api(path, request);
          if (!isCurrent()) return null;
          if (typeof onSuccess === 'function') onSuccess(data);
          if (isCurrent()) maybeOpenModal(modalEl, openModal);
          return data;
        } catch (error) {
          if (!isCurrent()) return null;
          if (typeof onError === 'function') onError(error);
          maybeOpenModal(modalEl, openModal);
          if (reportError) setStatus(error.message, true);
          return null;
        }
      });
    }

    function clientDisplayName(client) {
      return String(client?.name || client?.display_name || client?.full_name || 'Без имени').trim();
    }

    function normalizeClientSearchText(value) {
      return String(value || '')
        .toLowerCase()
        .replace(/ё/g, 'е')
        .normalize('NFKD')
        .replace(/[\u0300-\u036f]/g, '');
    }

    function normalizePhoneList(values, { preserveEmpty = false } = {}) {
      const rawItems = Array.isArray(values) ? values : [values];
      const phones = [];
      const seen = new Set();
      for (const raw of rawItems) {
        const phone = String(raw || '').replace(/\s+/g, ' ').trim();
        if (!phone && !preserveEmpty) continue;
        const key = phone && (/[^\x00-\x7f]/.test(phone)
          ? 'u:' + phone : 'a:' + (phone.replace(/\D+/g, '') || phone.toLowerCase()));
        if (key && seen.has(key)) continue;
        if (key) seen.add(key);
        phones.push(phone);
        if (phones.length >= CLIENT_PHONE_LIMIT) break;
      }
      return phones;
    }

    function clientPhoneList(client) {
      return normalizePhoneList([
        client?.phone,
        ...(Array.isArray(client?.phones) ? client.phones : []),
      ]);
    }

    function normalizeEmailList(values, { preserveEmpty = false } = {}) {
      const rawItems = Array.isArray(values) ? values : [values];
      const emails = [];
      const seen = new Set();
      for (const raw of rawItems) {
        const email = String(raw || '').replace(/\s+/g, '').trim();
        if (!email && !preserveEmpty) continue;
        const key = email.toLowerCase();
        if (key && seen.has(key)) continue;
        if (key) seen.add(key);
        emails.push(email);
        if (emails.length >= CLIENT_EMAIL_LIMIT) break;
      }
      return emails;
    }

    function clientEmailList(client) {
      return normalizeEmailList([
        client?.email,
        ...(Array.isArray(client?.emails) ? client.emails : []),
      ]);
    }

    function compactPhoneLine(client, fallback = 'телефон не указан') {
      const phones = clientPhoneList(client);
      return phones.length ? phones.join(' · ') : fallback;
    }

    function clientTypeDisplayLabel(value) {
      const normalized = String(value || '').trim().toLowerCase();
      const labels = {
        person: 'Физ. лицо',
        'фл': 'Физ. лицо',
        ip: 'ИП',
        'ип': 'ИП',
        ooo: 'ООО',
        'ооо': 'ООО',
        company: 'Юр. лицо',
        'юл': 'Юр. лицо',
      };
      return labels[normalized] || String(value || 'Физ. лицо').trim() || 'Физ. лицо';
    }

    function clientHasUnverifiedLinks(client) {
      return Array.isArray(client?.read_warnings)
        && client.read_warnings.includes('related_card_client_match_unverified');
    }

    function clientLastVisit(value) {
      if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return repairOrderListDateDisplayValue(value);
      return /^\d{1,2}\.\d{1,2}\.\d{2}(?:\d{2})?(?:[,\s]|$)/.test(value) ? value : formatDate(value);
    }

    function clientMetaLine(client) {
      const stats = client?.stats || {};
      const parts = [];
      const phonesLine = compactPhoneLine(client, '');
      if (phonesLine) parts.push(phonesLine);
      if (stats.repair_orders_total !== undefined) parts.push('ЗН: ' + stats.repair_orders_total);
      if (stats.vehicles_total !== undefined) parts.push('авто: ' + stats.vehicles_total);
      if (stats.last_visit) parts.push('последний: ' + clientLastVisit(stats.last_visit));
      if (clientHasUnverifiedLinks(client)) parts.push('СТАТИСТИКА НЕ ПОДТВЕРЖДЕНА');
      return parts.join(' · ') || 'нет данных';
    }

    function clientRowAriaLabel(client) {
      const stats = client?.stats || {};
      const type = clientTypeDisplayLabel(client?.type_label || client?.client_type || 'person');
      const parts = [
        clientDisplayName(client),
        'тип ' + type,
        compactPhoneLine(client, 'телефон не указан'),
      ];
      if (stats.repair_orders_total !== undefined) parts.push('заказ-нарядов ' + stats.repair_orders_total);
      if (stats.vehicles_total !== undefined) parts.push('автомобилей ' + stats.vehicles_total);
      if (stats.last_visit) parts.push('последний визит ' + clientLastVisit(stats.last_visit));
      if (clientHasUnverifiedLinks(client)) parts.push('статистика не подтверждена');
      return parts.filter(Boolean).join('. ');
    }

    function clientRowChipsHtml(client) {
      const stats = client?.stats || {};
      const chips = [
        stats.repair_orders_total !== undefined ? ('ЗН: ' + stats.repair_orders_total) : '',
        stats.vehicles_total !== undefined ? ('АВТО: ' + stats.vehicles_total) : '',
        stats.last_visit ? ('ПОСЛЕДНИЙ: ' + clientLastVisit(stats.last_visit)) : '',
      ].filter(Boolean);
      return chips.length
        ? '<div class="client-row__chips">' + chips.map((item) => '<span class="client-row__chip" title="' + escapeHtml(item) + '">' + escapeHtml(item) + '</span>').join('') + '</div>'
        : '';
    }

    function clientDebtAmountText(profile) {
      const orders = profile?.repair_orders;
      const total = profile?.meta?.repair_orders_total;
      const returned = profile?.meta?.repair_orders_returned;
      const warnings = profile?.meta?.read_warnings;
      if (!Array.isArray(orders) || !Number.isSafeInteger(total) || total < 0
          || !Number.isSafeInteger(returned) || returned > total || returned !== orders.length
          || (warnings != null && (!Array.isArray(warnings) || warnings.some((warning) =>
            typeof warning !== 'string' || ['related_card_client_match_unverified',
              'repair_order_payment_identity_unverified', 'repair_order_row_identity_unverified'].includes(warning))))) {
        return 'НЕТ ДАННЫХ';
      }
      const remaining = profile.meta.remaining_orders;
      if (returned < total) {
        if (returned === 0 || returned !== profile.meta.order_limit
            || !remaining || typeof remaining !== 'object' || Array.isArray(remaining)
            || remaining.count !== total - returned
            || typeof remaining.due_total !== 'string' || !/^\d+\.\d{2}$/.test(remaining.due_total)) {
          return 'НЕТ ДАННЫХ';
        }
      } else if (remaining !== undefined) {
        return 'НЕТ ДАННЫХ';
      }
      let debtMinor = 0;
      for (const order of (remaining ? [...orders, remaining] : orders)) {
        const value = order?.due_total;
        const text = String(value ?? '').trim().replace(',', '.');
        if (!['string', 'number'].includes(typeof value) || !/^\d+(?:\.\d{1,2})?$/.test(text)) {
          return 'НЕТ ДАННЫХ';
        }
        const [units, fraction = ''] = text.split('.');
        const minor = Number(units) * 100 + Number((fraction + '00').slice(0, 2));
        if (!Number.isSafeInteger(minor)) return 'НЕТ ДАННЫХ';
        debtMinor += minor;
        if (!Number.isSafeInteger(debtMinor)) return 'НЕТ ДАННЫХ';
      }
      const roundedRubles = Math.floor(debtMinor / 100) + (debtMinor % 100 >= 50 ? 1 : 0);
      return repairOrderFormatRubles(roundedRubles);
    }

    function setClientProfileEmptyState(isEmpty) {
      const empty = Boolean(isEmpty);
      els.clientProfilePane?.classList.toggle('is-empty', empty);
    }

    function syncClientsListSelection(mobile = false) {
      const list = mobile ? els.mobileClientsList : els.clientsList;
      if (!state.clientsLoaded || state.clientsLoadError || (mobile && state.mobileClientsLoading) || !list || !Array.isArray(state.clients)) return false;
      const rows = Array.from(list.children);
      const key = mobile ? 'mobileClientId' : 'clientId';
      const rowClass = mobile ? 'mobile-client-row' : 'client-row';
      if (rows.length !== state.clients.length || rows.some((row, index) =>
        !row.classList.contains(rowClass) || row.dataset[key] !== state.clients[index]?.id)) return false;
      if (!mobile) renderClientsMeta(state.clients);
      rows.forEach((row) => row.classList.toggle('is-active', row.dataset[key] === state.clientsActiveId));
      return true;
    }

    function renderClientProfileEmptyState(preserveList = false) {
      state.clientsProfileRequestSeq = (state.clientsProfileRequestSeq || 0) + 1;
      state.mobileClientProfileLoading = false;
      state.clientsActiveId = '';
      state.clientsActiveProfile = null;
      state.clientsDesktopProfile = null;
      state.clientsDraftRevision = null;
      state.clientVehicleEditor = null;
      setClientProfileEmptyState(true);
      if (els.clientProfileTitle) els.clientProfileTitle.textContent = 'КЛИЕНТ НЕ ВЫБРАН';
      if (els.clientProfilePhone) els.clientProfilePhone.textContent = 'ВЫБЕРИТЕ КЛИЕНТА ИЛИ УТОЧНИТЕ ПОИСК';
      if (els.clientDebtValue) els.clientDebtValue.textContent = '0 ₽';
      fillClientForm({ client_type: 'person', phones: [] });
      renderClientVehiclesList([]);
      if (els.clientOrdersList) els.clientOrdersList.innerHTML = '<div class="empty">ВЫБЕРИТЕ КЛИЕНТА, ЧТОБЫ УВИДЕТЬ ЗАКАЗ-НАРЯДЫ.</div>';
      if (!preserveList || !syncClientsListSelection()) renderClientsList();
    }

    function renderClientsMeta(clients) {
      if (els.clientsMeta) {
        const meta = state.clientsMetaState || {};
        const total = finiteNumber(meta.total, NaN);
        const returned = finiteNumber(meta.returned, NaN);
        const hasMore = Boolean(meta.has_more);
        if (!state.clientsMetaState) {
          els.clientsMeta.textContent = state.clientsQuery ? 'ПОИСК ПО ВСЕМ КЛИЕНТАМ...' : 'ЗАГРУЗКА КРАТКОГО СПИСКА...';
        } else if (state.clientsQuery) {
          if (Number.isFinite(total)) {
            els.clientsMeta.textContent = 'НАЙДЕНО: ' + (Number.isFinite(returned) ? returned : clients.length) + ' ИЗ ' + total + (hasMore ? ' · УТОЧНИТЕ ПОИСК' : '');
          } else {
            els.clientsMeta.textContent = clients.length ? ('НАЙДЕНО: ' + clients.length) : 'КЛИЕНТЫ НЕ НАЙДЕНЫ';
          }
        } else if (Number.isFinite(total)) {
          els.clientsMeta.textContent = total
            ? ('ПОКАЗАНО: ' + (Number.isFinite(returned) ? returned : clients.length) + ' ИЗ ' + total)
            : 'КЛИЕНТОВ ПОКА НЕТ';
        } else {
          els.clientsMeta.textContent = clients.length ? ('КЛИЕНТОВ: ' + clients.length) : 'КЛИЕНТОВ ПОКА НЕТ';
        }
      }
    }

    function renderClientsList() {
      if (state.clientsLoadError) {
        if (els.clientsMeta && els.clientsList) setModalListError(els.clientsMeta, els.clientsList,
          'ОШИБКА ЗАГРУЗКИ КЛИЕНТОВ.', 'ПОВТОРИТЕ ПОИСК ИЛИ ОТКРОЙТЕ СПИСОК СНОВА.');
        return;
      }
      if (!state.clientsLoaded) {
        if (els.clientsMeta) els.clientsMeta.textContent = state.clientsQuery ? 'ПОИСК ПО ВСЕМ КЛИЕНТАМ...' : 'ЗАГРУЗКА КРАТКОГО СПИСКА...';
        if (els.clientsList) els.clientsList.innerHTML = '<div class="empty">ЗАГРУЗКА КЛИЕНТОВ...</div>';
        return;
      }
      const clients = Array.isArray(state.clients) ? state.clients : [];
      renderClientsMeta(clients);
      if (!els.clientsList) return;
      if (!clients.length) {
        els.clientsList.innerHTML = '<div class="empty">КЛИЕНТЫ НЕ НАЙДЕНЫ.</div>';
        return;
      }
      els.clientsList.innerHTML = clients.map((client) => {
        const activeClass = client.id === state.clientsActiveId ? ' is-active' : '';
        const displayName = clientDisplayName(client);
        const rowLabel = clientRowAriaLabel(client);
        const typeLabel = clientTypeDisplayLabel(client.type_label || client.client_type || 'person');
        return '<button class="client-row' + activeClass + '" type="button" data-client-id="' + escapeHtml(client.id) + '" aria-label="Клиент ' + escapeHtml(rowLabel) + '" title="' + escapeHtml(rowLabel) + '">'
          + '<div class="client-row__title"><span class="client-row__name" title="' + escapeHtml(displayName) + '">' + escapeHtml(displayName) + '</span><span class="client-type-badge">' + escapeHtml(typeLabel) + '</span></div>'
          + '<div class="client-row__meta">' + escapeHtml(clientMetaLine(client)) + '</div>'
          + clientRowChipsHtml(client)
          + '</button>';
      }).join('');
    }

    function refreshClientPhoneRefs() {
      els.clientPhoneFields = document.getElementById('clientPhoneFields');
      els.clientPhoneInput = document.getElementById('clientPhoneInput');
      els.clientPhoneAddButton = document.getElementById('clientPhoneAddButton');
    }

    function refreshClientEmailRefs() {
      els.clientEmailFields = document.getElementById('clientEmailFields');
      els.clientEmailInput = document.getElementById('clientEmailInput');
      els.clientEmailAddButton = document.getElementById('clientEmailAddButton');
    }

    function renderClientPhoneFields(values = ['']) {
      refreshClientPhoneRefs();
      if (!els.clientPhoneFields) return;
      const visible = normalizePhoneList(values, { preserveEmpty: true });
      if (!visible.length) visible.push('');
      els.clientPhoneFields.innerHTML = visible.map((phone, index) => {
        const inputId = index === 0 ? 'clientPhoneInput' : 'clientPhoneInput' + (index + 1);
        const actionButton = index === 0
          ? '<button class="btn btn--ghost client-phone-add" id="clientPhoneAddButton" type="button" data-client-phone-add="true" title="Добавить телефон">+</button>'
          : '<button class="btn btn--ghost client-phone-remove" type="button" data-client-phone-remove="' + index + '" title="Удалить телефон">×</button>';
        return '<div class="client-phone-row">'
          + '<input id="' + inputId + '" data-client-phone-input="' + index + '" type="text" maxlength="80" autocomplete="new-password" autocapitalize="off" autocorrect="off" spellcheck="false" value="' + escapeHtml(phone) + '">'
          + actionButton
          + '</div>';
      }).join('');
      refreshClientPhoneRefs();
      if (els.clientPhoneAddButton) els.clientPhoneAddButton.disabled = visible.length >= CLIENT_PHONE_LIMIT;
    }

    function readClientPhoneFields() {
      refreshClientPhoneRefs();
      const inputs = Array.from(els.clientPhoneFields?.querySelectorAll('[data-client-phone-input]') || []);
      return normalizePhoneList(inputs.map((input) => input.value));
    }

    function addClientPhoneField() {
      const current = readClientPhoneFields();
      const next = current.length ? current.slice() : [''];
      if (next.length >= CLIENT_PHONE_LIMIT) return;
      next.push('');
      renderClientPhoneFields(next);
      const input = document.getElementById('clientPhoneInput' + next.length);
      if (input instanceof HTMLInputElement) input.focus();
      updateClientSaveButtonState();
    }

    function removeClientPhoneField(index) {
      const normalizedIndex = finiteNumber(index, NaN);
      if (!Number.isInteger(normalizedIndex) || normalizedIndex <= 0) return;
      const inputs = Array.from(els.clientPhoneFields?.querySelectorAll('[data-client-phone-input]') || []);
      const values = inputs.map((input) => input.value);
      values.splice(normalizedIndex, 1);
      renderClientPhoneFields(values.length ? values : ['']);
      updateClientSaveButtonState();
    }

    function renderClientEmailFields(values = ['']) {
      refreshClientEmailRefs();
      if (!els.clientEmailFields) return;
      const visible = normalizeEmailList(values, { preserveEmpty: true });
      if (!visible.length) visible.push('');
      els.clientEmailFields.innerHTML = visible.map((email, index) => {
        const inputId = index === 0 ? 'clientEmailInput' : 'clientEmailInput' + (index + 1);
        const actionButton = index === 0
          ? '<button class="btn btn--ghost client-email-add" id="clientEmailAddButton" type="button" data-client-email-add="true" title="Добавить e-mail">+</button>'
          : '<button class="btn btn--ghost client-email-remove" type="button" data-client-email-remove="' + index + '" title="Удалить e-mail">×</button>';
        return '<div class="client-email-row">'
          + '<input id="' + inputId + '" data-client-email-input="' + index + '" type="email" maxlength="160" autocomplete="new-password" autocapitalize="off" autocorrect="off" spellcheck="false" value="' + escapeHtml(email) + '">'
          + actionButton
          + '</div>';
      }).join('');
      refreshClientEmailRefs();
      if (els.clientEmailAddButton) els.clientEmailAddButton.disabled = visible.length >= CLIENT_EMAIL_LIMIT;
    }

    function readClientEmailFields() {
      refreshClientEmailRefs();
      const inputs = Array.from(els.clientEmailFields?.querySelectorAll('[data-client-email-input]') || []);
      return normalizeEmailList(inputs.map((input) => input.value));
    }

    function addClientEmailField() {
      const current = readClientEmailFields();
      const next = current.length ? current.slice() : [''];
      if (next.length >= CLIENT_EMAIL_LIMIT) return;
      next.push('');
      renderClientEmailFields(next);
      const input = document.getElementById('clientEmailInput' + next.length);
      if (input instanceof HTMLInputElement) input.focus();
      updateClientSaveButtonState();
    }

    function removeClientEmailField(index) {
      const normalizedIndex = finiteNumber(index, NaN);
      if (!Number.isInteger(normalizedIndex) || normalizedIndex <= 0) return;
      const inputs = Array.from(els.clientEmailFields?.querySelectorAll('[data-client-email-input]') || []);
      const values = inputs.map((input) => input.value);
      values.splice(normalizedIndex, 1);
      renderClientEmailFields(values.length ? values : ['']);
      updateClientSaveButtonState();
    }

    function resetClientForm() {
      if (state.clientMutationRequest) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ КЛИЕНТА.', true);
        return;
      }
      if (protectClientDraft()) return;
      state.clientsProfileRequestSeq = (state.clientsProfileRequestSeq || 0) + 1;
      state.mobileClientProfileLoading = false;
      state.clientsActiveId = '';
      state.clientsActiveProfile = null;
      state.clientVehicleEditor = null;
      setClientProfileEmptyState(false);
      const blank = {
        client_type: 'person',
        last_name: '',
        first_name: '',
        middle_name: '',
        display_name: '',
        phone: '',
        phones: [],
        email: '',
        emails: [],
        comment: '',
        legal_name: '',
        short_name: '',
        inn: '',
        kpp: '',
        ogrn: '',
        checking_account: '',
        bank_name: '',
        bik: '',
        correspondent_account: '',
        legal_address: '',
        actual_address: '',
        contact_person: '',
        contact_position: '',
      };
      fillClientForm(blank);
      renderClientProfile({ client: blank, vehicles: [], repair_orders: [], meta: { repair_orders_total: 0, repair_orders_returned: 0 } });
      renderClientsList();
    }

    function fillClientForm(client) {
      if (els.clientTypeInput) els.clientTypeInput.value = client.client_type || 'person';
      if (els.clientLastNameInput) els.clientLastNameInput.value = client.last_name || '';
      if (els.clientFirstNameInput) els.clientFirstNameInput.value = client.first_name || '';
      if (els.clientMiddleNameInput) els.clientMiddleNameInput.value = client.middle_name || '';
      if (els.clientDisplayNameInput) els.clientDisplayNameInput.value = client.display_name || '';
      renderClientPhoneFields(clientPhoneList(client));
      renderClientEmailFields(clientEmailList(client));
      if (els.clientCommentInput) els.clientCommentInput.value = client.comment || '';
      if (els.clientLegalNameInput) els.clientLegalNameInput.value = client.legal_name || '';
      if (els.clientShortNameInput) els.clientShortNameInput.value = client.short_name || '';
      if (els.clientInnInput) els.clientInnInput.value = client.inn || '';
      if (els.clientKppInput) els.clientKppInput.value = client.kpp || '';
      if (els.clientOgrnInput) els.clientOgrnInput.value = client.ogrn || '';
      if (els.clientCheckingAccountInput) els.clientCheckingAccountInput.value = client.checking_account || '';
      if (els.clientBankNameInput) els.clientBankNameInput.value = client.bank_name || '';
      if (els.clientBikInput) els.clientBikInput.value = client.bik || '';
      if (els.clientCorrespondentAccountInput) els.clientCorrespondentAccountInput.value = client.correspondent_account || '';
      if (els.clientLegalAddressInput) els.clientLegalAddressInput.value = client.legal_address || '';
      if (els.clientActualAddressInput) els.clientActualAddressInput.value = client.actual_address || '';
      if (els.clientContactPersonInput) els.clientContactPersonInput.value = client.contact_person || '';
      if (els.clientContactPositionInput) els.clientContactPositionInput.value = client.contact_position || '';
      const orgMode = ['ip', 'ooo', 'company'].includes(String(client.client_type || 'person'));
      if (els.clientRequisitesDetails) els.clientRequisitesDetails.open = orgMode;
      state.clientsDraftBaseline = clientFormDirtySnapshot();
      updateClientSaveButtonState();
    }

    function clientProfileVehicleKey(vehicle, index = 0) {
      const cardId = String(vehicle?.card_id || '').trim();
      if (cardId) return 'c:' + cardId;
      const id = String(vehicle?.id || '').trim();
      return id ? ('v:' + id) : ('i:' + index);
    }

    function beginCandidateVehicleCreation(clientId, vehicle) {
      const key = 'autostop:client-vehicle:' + JSON.stringify([clientId, String(vehicle?.card_id || '').trim()]);
      let stored;
      try { stored = window.sessionStorage.getItem(key); }
      catch (_) { throw new Error('НЕВОЗМОЖНО ПРОВЕРИТЬ СОСТОЯНИЕ СОХРАНЕНИЯ АВТОМОБИЛЯ. ПОВТОР ОСТАНОВЛЕН.'); }
      if (state.clientCandidateVehicleEffects.has(key) || stored !== null) throw new Error('РЕЗУЛЬТАТ СОЗДАНИЯ АВТОМОБИЛЯ НЕ ПОДТВЕРЖДЁН. ПРОВЕРЬТЕ ПРОФИЛЬ КЛИЕНТА; ПОВТОР ОСТАНОВЛЕН. ПОСЛЕ ПРОВЕРКИ ОТКРОЙТЕ НОВУЮ ВКЛАДКУ.');
      const effect = { key, generation: state.viewerStateGeneration };
      state.clientCandidateVehicleEffects.set(key, effect);
      try {
        window.sessionStorage.setItem(key, '1');
        if (window.sessionStorage.getItem(key) !== '1') throw new Error('storage');
      } catch (_) { throw new Error('НЕВОЗМОЖНО СОХРАНИТЬ ЗАЩИТУ ОТ ПОВТОРА. ОПЕРАЦИЯ ОСТАНОВЛЕНА.'); }
      return effect;
    }

    function clientVehicleErrorIsDefinite(error) {
      return Boolean(error && error.status >= 400 && error.status < 500 && ![408, 429].includes(error.status)
        && ['validation_error', 'client_update_conflict', 'client_vehicle_conflict', 'client_vehicle_id_conflict', 'client_vehicle_reference_conflict', 'client_ambiguous', 'client_vehicle_ambiguous', 'not_found'].includes(error.code));
    }

    function finishCandidateVehicleCreation(effect, { confirmed = false, error = null } = {}) {
      if (!effect || state.viewerStateGeneration !== effect.generation
          || state.clientCandidateVehicleEffects.get(effect.key) !== effect) return;
      if (confirmed || clientVehicleErrorIsDefinite(error)) {
        try {
          window.sessionStorage.removeItem(effect.key);
          if (window.sessionStorage.getItem(effect.key) !== null) return;
        } catch (_) {
          try { window.sessionStorage.setItem(effect.key, '1'); } catch (_) { /* Keep the in-memory block. */ }
          return;
        }
        state.clientCandidateVehicleEffects.delete(effect.key);
      }
    }

    function clientVehicleFormHtml(vehicle = {}, key = '__new__') {
      return '<div class="client-vehicle-form" data-client-vehicle-editor="' + escapeHtml(key) + '">'
        + '<div class="field field--compact"><label>МОДЕЛЬ / НАЗВАНИЕ</label><input data-client-vehicle-field="vehicle" type="text" maxlength="160" value="' + escapeHtml(vehicle.vehicle || '') + '"></div>'
        + '<div class="field field--compact"><label>VIN</label><input data-client-vehicle-field="vin" type="text" maxlength="80" value="' + escapeHtml(vehicle.vin || '') + '"></div>'
        + '<div class="field field--compact"><label>ГОСНОМЕР</label><input data-client-vehicle-field="license_plate" type="text" maxlength="80" value="' + escapeHtml(vehicle.license_plate || vehicle.registration_plate || '') + '"></div>'
        + '<div data-client-vehicle-feedback role="alert" hidden></div>'
        + '<div class="client-vehicle-form__actions">'
        + '<button class="btn btn--ghost" type="button" data-client-vehicle-cancel="' + escapeHtml(key) + '">ОТМЕНА</button>'
        + '<button class="btn btn--accent" type="button" data-client-vehicle-save="' + escapeHtml(key) + '">СОХРАНИТЬ</button>'
        + '</div>'
        + '</div>';
    }

    function vehicleTentativeSummary(profile) {
      const labels = { make_display: 'Марка', model_display: 'Модель' };
      const fields = Array.isArray(profile?.tentative_fields) ? profile.tentative_fields : [];
      const names = fields.map((field) => (VEHICLE_FIELD_MAP[field]?.label || labels[field] || field) + (profile[field] ? (' — ' + profile[field]) : ''));
      return names.length ? ('Предположительно: ' + names.join(', ')) : '';
    }

    function renderClientVehicleItem(vehicle, index) {
      const key = clientProfileVehicleKey(vehicle, index);
      const editor = state.clientVehicleEditor || {};
      if (editor.key === key) return clientVehicleFormHtml(vehicle, key);
      const title = String(vehicle?.vehicle || [vehicle?.brand, vehicle?.model, vehicle?.year].filter(Boolean).join(' ') || 'Автомобиль').trim();
      const meta = [vehicle?.license_plate, vehicle?.vin].filter(Boolean).join(' · ') || 'VIN / номер не указан';
      const tentative = vehicleTentativeSummary(vehicle);
      const isStored = Boolean(String(vehicle?.id || '').trim()) && !vehicle?.card_id;
      const source = isStored ? 'профиль клиента' : 'из связанной карточки';
      const deleteButton = isStored
        ? '<button class="btn btn--ghost" type="button" data-client-vehicle-delete="' + escapeHtml(key) + '">УДАЛИТЬ</button>'
        : '<button class="btn btn--ghost" type="button" disabled title="Измените данные в связанной карточке">УДАЛИТЬ</button>';
      return '<div class="client-mini client-mini--vehicle" data-client-vehicle-key="' + escapeHtml(key) + '">'
        + '<div class="client-mini__vehicle-head">'
        + '<div><div class="client-mini__vehicle-title">' + escapeHtml(title) + '</div><div class="client-mini__meta">' + escapeHtml(meta) + '</div><div class="client-mini__vehicle-source">' + escapeHtml(source) + '</div>'
        + (tentative ? '<div class="client-mini__meta" data-vehicle-tentative="true">' + escapeHtml(tentative) + '</div>' : '') + '</div>'
        + '<div class="client-mini__vehicle-actions">'
        + '<button class="btn" type="button" data-client-vehicle-edit="' + escapeHtml(key) + '">РЕДАКТ.</button>'
        + deleteButton
        + '</div>'
        + '</div>'
        + '</div>';
    }

    function renderClientVehiclesList(vehicles) {
      if (!els.clientVehiclesList) return;
      const items = Array.isArray(vehicles) ? vehicles : [];
      const addForm = state.clientVehicleEditor?.key === '__new__'
        ? clientVehicleFormHtml({}, '__new__')
        : '';
      const listHtml = items.length
        ? items.map((vehicle, index) => renderClientVehicleItem(vehicle, index)).join('')
        : '<div class="empty">МАШИН ПОКА НЕТ.</div>';
      els.clientVehiclesList.innerHTML = addForm + listHtml;
    }

    function clientProfileTruncation(shown, total, meta, className) {
      if (shown >= total) return '';
      const warning = meta?.read_warnings?.includes('related_card_client_match_unverified') ? ' · СВЯЗИ НЕ ПОДТВЕРЖДЕНЫ' : '';
      return '<div class="' + className + '">ПОКАЗАНО ' + shown + ' ИЗ ' + total + ' В ПРОФИЛЕ' + warning + '</div>';
    }

    function clientProfileUnverifiedNote(meta, alreadyShown) {
      return !alreadyShown && meta?.read_warnings?.includes('related_card_client_match_unverified')
        ? ' · ЧАСТЬ СВЯЗЕЙ НЕ ПОДТВЕРЖДЕНА' : '';
    }

    function clientOrderTotalText(value) {
      const match = typeof value === 'string' ? value.match(/^(-?)(\d+)(?:\.(\d{1,2}))?$/) : null;
      if (!match) return 'НЕТ ДАННЫХ';
      const digits = match[2].replace(/^0+(?=\d)/, ''), groups = [];
      for (let end = digits.length; end > 0; end -= 3) groups.push(digits.slice(Math.max(0, end - 3), end));
      const fraction = (match[3] || '').padEnd(2, '0');
      return match[1] + groups.reverse().join('\u00a0') + (fraction === '00' ? '' : ',' + fraction) + ' ₽';
    }

    function renderClientProfile(data) {
      const client = data?.client || {};
      state.clientsActiveProfile = data || null;
      state.clientsDesktopProfile = data || null;
      state.clientsDraftRevision = { version: client.updated_at || '', conflict: false };
      setClientProfileEmptyState(false);
      if (els.clientProfileTitle) els.clientProfileTitle.textContent = clientDisplayName(client);
      const orders = Array.isArray(data?.repair_orders) ? data.repair_orders : [];
      if (els.clientProfilePhone) {
        els.clientProfilePhone.textContent = compactPhoneLine(client, 'ТЕЛЕФОН НЕ УКАЗАН')
          + clientProfileUnverifiedNote(data?.meta, orders.length > 0 && orders.length < data?.meta?.repair_orders_total);
      }
      if (els.clientDebtValue) {
        els.clientDebtValue.textContent = clientDebtAmountText(data);
      }
      fillClientForm(client);
      const vehicles = Array.isArray(data?.vehicles) ? data.vehicles : [];
      renderClientVehiclesList(vehicles);
      els.clientOrdersList.innerHTML = orders.length
        ? orders.map((order) => {
          const statusKey = normalizeRepairOrderStatus(order?.status);
          const statusLabel = repairOrderStatusLabel(statusKey);
          const totalLabel = clientOrderTotalText(order?.grand_total);
          const orderMeta = [clientLastVisit(order.opened_at || order.date), order.vehicle].filter(Boolean).join(' · ') || 'ДАННЫЕ О ЗАКАЗ-НАРЯДЕ ОТСУТСТВУЮТ';
          return '<button class="client-mini client-mini--order" type="button" data-open-repair-order-card="' + escapeHtml(order.card_id || '') + '">' +
            '<div class="client-mini__order-head"><strong class="client-mini__order-number">№ ' + escapeHtml(order.number || '-') + '</strong><span class="client-mini__order-status" data-status="' + escapeHtml(statusKey) + '">' + escapeHtml(statusLabel.toUpperCase()) + '</span></div>' +
            '<div class="client-mini__order-meta">' + escapeHtml(orderMeta) + '</div>' +
            '<div class="client-mini__order-total-row"><span class="client-mini__order-total-label">СУММА</span><span class="client-mini__order-total-value">' + escapeHtml(totalLabel) + '</span></div>' +
          '</button>';
        }).join('') + clientProfileTruncation(orders.length, data.meta.repair_orders_total, data.meta, 'client-mini__meta')
        : '<div class="empty">ЗАКАЗ-НАРЯДОВ ПОКА НЕТ.</div>';
    }

    function readClientFormPayload() {
      const phones = readClientPhoneFields();
      const emails = readClientEmailFields();
      return {
        client_type: els.clientTypeInput?.value || 'person',
        last_name: els.clientLastNameInput?.value || '',
        first_name: els.clientFirstNameInput?.value || '',
        middle_name: els.clientMiddleNameInput?.value || '',
        display_name: els.clientDisplayNameInput?.value || '',
        phone: phones[0] || '',
        phones,
        email: emails[0] || '',
        emails,
        comment: els.clientCommentInput?.value || '',
        legal_name: els.clientLegalNameInput?.value || '',
        short_name: els.clientShortNameInput?.value || '',
        inn: els.clientInnInput?.value || '',
        kpp: els.clientKppInput?.value || '',
        ogrn: els.clientOgrnInput?.value || '',
        checking_account: els.clientCheckingAccountInput?.value || '',
        bank_name: els.clientBankNameInput?.value || '',
        bik: els.clientBikInput?.value || '',
        correspondent_account: els.clientCorrespondentAccountInput?.value || '',
        legal_address: els.clientLegalAddressInput?.value || '',
        actual_address: els.clientActualAddressInput?.value || '',
        contact_person: els.clientContactPersonInput?.value || '',
        contact_position: els.clientContactPositionInput?.value || '',
      };
    }

    function clientFormDirtySnapshot() {
      return JSON.stringify(readClientFormPayload());
    }

    function clientHasDraft() {
      return Boolean(state.clientVehicleEditor || (state.clientsDraftBaseline && clientFormDirtySnapshot() !== state.clientsDraftBaseline));
    }

    function protectClientDraft(vehicleOnly = false) {
      if (!vehicleOnly && state.clientProfileSaveCheckpoint?.receipt?.meta?.created === false && state.clientProfileSaveCheckpoint.effect) {
        setStatus('НЕ УДАЛОСЬ СНЯТЬ ЗАЩИТУ СОЗДАНИЯ КЛИЕНТА. ПОВТОРИТЕ СОХРАНЕНИЕ.', true);
        return true;
      }
      if (!(vehicleOnly ? state.clientVehicleEditor : clientHasDraft())) return false;
      if (!vehicleOnly && window.confirm('Отменить несохранённые изменения клиента и автомобиля?')) return false;
      const message = 'СНАЧАЛА СОХРАНИТЕ ИЛИ ВЕРНИТЕ ИЗМЕНЕНИЯ.';
      if (els.clientsMeta) els.clientsMeta.textContent = message;
      setStatus(message, true);
      return true;
    }

    function updateClientSaveButtonState() {
      if (!els.clientSaveButton) return;
      const baseline = String(state.clientsDraftBaseline || '');
      const current = clientFormDirtySnapshot();
      const dirty = Boolean(baseline && current !== baseline);
      els.clientSaveButton.disabled = !dirty || Boolean(state.clientMutationRequest);
      els.clientSaveButton.classList.toggle('is-dirty', dirty);
      els.clientSaveButton.setAttribute('aria-disabled', els.clientSaveButton.disabled ? 'true' : 'false');
    }

    function handleClientFormChange(event) {
      const target = event?.target;
      if (!(target instanceof HTMLElement)) return;
      if (!target.closest('#clientProfileFormFields')) return;
      updateClientSaveButtonState();
    }

    async function loadClients({ openModal = false, reopenRefresh = false } = {}) {
      const query = String(els.clientsSearchInput?.value ?? state.clientsQuery ?? '').trim();
      const cachedMeta = reopenRefresh && !query && state.clientsLoaded ? state.clientsConfirmedListMeta : null;
      state.clientsQuery = query;
      const requestSeq = Math.trunc(finiteNonNegativeNumber(state.clientsRequestSeq)) + 1;
      state.clientsRequestSeq = requestSeq;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const ownsRequest = () => state.clientsRequestSeq === requestSeq && state.viewerStateGeneration === viewerStateGeneration;
      const isCurrentRequest = () => ownsRequest() && state.operatorSessionToken === operatorSessionToken;
      state.clientsMetaState = null;
      state.clientsLoadError = false;
      if (!state.clientsLoaded) renderClientsList();
      if (els.clientsMeta) els.clientsMeta.textContent = query ? 'ПОИСК ПО ВСЕМ КЛИЕНТАМ...' : 'ЗАГРУЗКА КРАТКОГО СПИСКА...';
      const path = query
        ? '/api/search_clients?query=' + encodeURIComponent(query) + '&limit=' + CLIENTS_SEARCH_LIMIT
        : '/api/list_clients?limit=' + CLIENTS_INITIAL_LIMIT + '&include_stats=false';
      const data = await loadModalData(path, {
        openModal,
        modalEl: els.clientsModal,
        isCurrent: isCurrentRequest,
        reportError: !cachedMeta,
        onSuccess: (payload) => {
          if (!isCurrentRequest()) return;
          const clients = payload?.clients, meta = payload?.meta;
          const limit = query ? CLIENTS_SEARCH_LIMIT : CLIENTS_INITIAL_LIMIT;
          if (!Array.isArray(clients) || !meta || typeof meta !== 'object' || Array.isArray(meta)
              || ![meta.total, meta.returned].every((value) => Number.isSafeInteger(value) && value >= 0)
              || meta.returned !== clients.length || meta.returned !== Math.min(meta.total, limit)
              || typeof meta.has_more !== 'boolean' || meta.has_more !== (meta.total > meta.returned)
              || (query ? typeof meta.query !== 'string' : meta.include_stats !== false)
              || new Set(clients.map((client) => client?.id)).size !== clients.length
              || !clients.every((client) => client && typeof client === 'object' && !Array.isArray(client)
                && typeof client.id === 'string' && client.id && client.id === client.id.trim()
                && typeof client.name === 'string' && client.name.trim()
                && typeof client.client_type === 'string' && typeof client.type_label === 'string'
                && typeof client.phone === 'string' && Array.isArray(client.phones)
                && client.phones.every((phone) => typeof phone === 'string') && Array.isArray(client.vehicles_preview)
                && (client.read_warnings === undefined || (Array.isArray(client.read_warnings) && client.read_warnings.every((warning) => typeof warning === 'string')))
                && ((!query && client.stats === undefined) || (client.stats && typeof client.stats === 'object' && !Array.isArray(client.stats)
                  && ['cards_total', 'repair_orders_total', 'active_repair_orders', 'closed_repair_orders', 'vehicles_total'].every((key) => Number.isSafeInteger(client.stats[key]) && client.stats[key] >= 0)
                  && typeof client.stats.last_visit === 'string')))) {
            throw new Error('СПИСОК КЛИЕНТОВ НЕ ПОДТВЕРЖДЁН.');
          }
          const sameClients = state.clientsLoaded && JSON.stringify(state.clients) === JSON.stringify(clients);
          state.clientsMetaState = meta;
          state.clientsConfirmedListMeta = query ? null : meta;
          state.clients = clients;
          state.clientsLoaded = true;
          if (!sameClients || !syncClientsListSelection()) renderClientsList();
        },
        onError: (error) => {
          const desktopOpen = els.clientsModal?.classList.contains('is-open');
          const mobileOpen = state.mobileView === 'more' && state.mobileMorePanel === 'clients';
          if (cachedMeta && !desktopOpen && !mobileOpen) {
            state.clientsMetaState = cachedMeta;
            return;
          }
          state.clientsLoaded = false;
          state.clientsLoadError = true;
          if (desktopOpen) {
            setModalListError(els.clientsMeta, els.clientsList, 'ОШИБКА ЗАГРУЗКИ КЛИЕНТОВ.', error.message);
          }
          if (cachedMeta) setStatus(error.message, true);
        },
      });
      if (!isCurrentRequest()) {
        if (ownsRequest()) {
          state.clientsLoaded = false;
          state.clientsMetaState = null;
          state.clientsLoadError = true;
          state.mobileClientsLoading = false;
          if (els.clientsModal?.classList.contains('is-open')) renderClientsList();
          if (state.mobileView === 'more' && state.mobileMorePanel === 'clients') renderMobileClientsPanel();
        }
        return data;
      }
      state.mobileClientsLoading = false;
      if (state.mobileView === 'more' && state.mobileMorePanel === 'clients') renderMobileClientsPanel();
      if (openModal && !state.clientsActiveId && !state.clientsActiveProfile) {
        renderClientProfileEmptyState();
      }
      return data;
    }

    function clientProfileReadValid(data, clientId, orderLimit = 30) {
      const client = data?.client, meta = data?.meta;
      const validId = (value) => typeof value === 'string' && value === value.trim();
      return Boolean(client && client.id === clientId
        && 'client_type last_name first_name middle_name display_name phone email comment legal_name short_name inn kpp ogrn checking_account bank_name bik correspondent_account legal_address actual_address contact_person contact_position created_at updated_at'.split(' ').every((key) => typeof client[key] === 'string')
        && Array.isArray(client.phones) && client.phones.every((value) => typeof value === 'string')
        && Array.isArray(client.emails) && client.emails.every((value) => typeof value === 'string')
        && [client.vehicles, data.vehicles, data.repair_orders].every((items) => Array.isArray(items)
          && items.every((item) => item && typeof item === 'object' && !Array.isArray(item)))
        && client.vehicles.every((vehicle) => validId(vehicle.id) && Boolean(vehicle.id))
        && new Set(client.vehicles.map((vehicle) => vehicle.id)).size === client.vehicles.length
        && data.vehicles.every((vehicle) => validId(vehicle.id) && validId(vehicle.card_id)
          && Boolean(vehicle.id || vehicle.card_id))
        && new Set(data.vehicles.map(clientProfileVehicleKey)).size === data.vehicles.length
        && (() => {
          const stored = new Map(client.vehicles.map((vehicle) => [vehicle.id, vehicle]));
          return data.vehicles.every((vehicle) => {
            if (vehicle.card_id) return true;
            const source = stored.get(vehicle.id);
            return source && ['vehicle', 'vin', 'license_plate', 'brand', 'model', 'year']
              .every((field) => typeof vehicle[field] === 'string' && vehicle[field] === source[field])
              && (!vehicle.registration_plate || vehicle.registration_plate === vehicle.license_plate);
          });
        })()
        && meta && typeof meta === 'object' && !Array.isArray(meta) && meta.order_limit === orderLimit
        && [meta.repair_orders_total, meta.repair_orders_returned, meta.vehicles_total].every((value) => Number.isSafeInteger(value) && value >= 0)
        && meta.vehicles_total === data.vehicles.length && meta.repair_orders_returned === data.repair_orders.length
        && meta.repair_orders_returned === Math.min(meta.repair_orders_total, orderLimit)
        && client.stats && typeof client.stats === 'object' && !Array.isArray(client.stats)
        && client.stats.vehicles_total === meta.vehicles_total && client.stats.repair_orders_total === meta.repair_orders_total
        && (meta.read_warnings === undefined || (Array.isArray(meta.read_warnings) && meta.read_warnings.every((warning) => typeof warning === 'string'))));
    }

    function beginClientProfileSelection(clientId, orderLimit, requestSeq) {
      const viewer = state.viewerStateGeneration, token = state.operatorSessionToken;
      const request = { clientId, orderLimit };
      request.owns = () => state.clientsProfileSelectionRequest === request && state.viewerStateGeneration === viewer && state.clientsProfileRequestSeq === requestSeq && state.clientsActiveId === clientId;
      request.isCurrent = () => request.owns() && state.operatorSessionToken === token;
      state.clientsProfileSelectionRequest = request;
      return request;
    }

    function clientProfileSelectionPending(clientId, orderLimit) {
      const request = state.clientsProfileSelectionRequest;
      return Boolean(request && request.clientId === String(clientId || '').trim()
        && request.orderLimit === orderLimit && request.isCurrent());
    }

    async function selectClient(clientId) {
      const normalizedId = String(clientId || '').trim();
      if (!normalizedId) return;
      if (typeof renderClientProfileEmptyState === 'function') renderClientProfileEmptyState(true);
      const requestSeq = (state.clientsProfileRequestSeq || 0) + 1;
      state.clientsProfileRequestSeq = requestSeq;
      state.clientsActiveId = normalizedId;
      const request = beginClientProfileSelection(normalizedId, 30, requestSeq);
      const isCurrent = request.isCurrent;
      try {
        const data = await api('/api/get_client?client_id=' + encodeURIComponent(normalizedId) + '&order_limit=30&include_debt=true');
        if (!isCurrent()) return;
        if (!clientProfileReadValid(data, normalizedId)) throw new Error('ПРОФИЛЬ КЛИЕНТА НЕ ПОДТВЕРЖДЁН.');
        state.clientVehicleEditor = null;
        renderClientProfile(data);
        if (!syncClientsListSelection()) renderClientsList();
      } catch (error) {
        if (isCurrent()) {
          if (els.clientProfileTitle) els.clientProfileTitle.textContent = 'ПРОФИЛЬ НЕ ЗАГРУЖЕН';
          if (els.clientProfilePhone) els.clientProfilePhone.textContent = 'ВЫБЕРИТЕ КЛИЕНТА ПОВТОРНО';
          setStatus(error.message, true);
        }
      } finally {
        if (request.owns() && !isCurrent()) {
          if (els.clientProfileTitle) els.clientProfileTitle.textContent = 'ПРОФИЛЬ НЕ ЗАГРУЖЕН';
          if (els.clientProfilePhone) els.clientProfilePhone.textContent = 'ВЫБЕРИТЕ КЛИЕНТА ПОВТОРНО';
        }
        if (state.clientsProfileSelectionRequest === request) state.clientsProfileSelectionRequest = null;
      }
    }

    function activeClientVehicles() {
      return Array.isArray(state.clientsActiveProfile?.vehicles)
        ? state.clientsActiveProfile.vehicles
        : [];
    }

    function findActiveClientVehicle(key) {
      const normalizedKey = String(key || '').trim();
      return activeClientVehicles().find((vehicle, index) => clientProfileVehicleKey(vehicle, index) === normalizedKey) || null;
    }

    function clientDesktopSelectionMatches() {
      const selectedId = String(state.clientsActiveId || '').trim();
      const displayedId = String(state.clientsDesktopProfile?.client?.id || '').trim();
      return Boolean(state.clientsDesktopProfile) && state.clientsDesktopProfile === state.clientsActiveProfile
        && selectedId === displayedId && !els.clientProfilePane?.classList.contains('is-empty');
    }

    function startClientVehicleEditor(key) {
      if (!clientDesktopSelectionMatches()) return;
      if (protectClientDraft(true)) return;
      if (!state.clientsActiveId && key !== '__new__') return;
      state.clientVehicleEditor = {
        key: String(key || '__new__'),
        expectedClientUpdatedAt: state.clientsDesktopProfile?.client?.updated_at,
      };
      renderClientVehiclesList(activeClientVehicles());
    }

    function readClientVehicleEditorPayload(key) {
      const normalizedKey = String(key || '').trim();
      const form = Array.from(els.clientVehiclesList?.querySelectorAll('[data-client-vehicle-editor]') || [])
        .find((item) => item.getAttribute('data-client-vehicle-editor') === normalizedKey);
      const fieldValue = (field) => String(form?.querySelector('[data-client-vehicle-field="' + field + '"]')?.value || '').trim();
      return {
        vehicle: fieldValue('vehicle'),
        vin: fieldValue('vin'),
        license_plate: fieldValue('license_plate'),
      };
    }

    function beginClientMutation({ allowNew = false } = {}) {
      if (state.clientMutationRequest) return null;
      const clientId = String(state.clientsActiveId || '').trim();
      if (!allowNew && !clientId) return null;
      if (!clientDesktopSelectionMatches()) return null;
      const request = {};
      const context = captureViewerRequestContext();
      const profileRequestSeq = state.clientsProfileRequestSeq || 0;
      state.clientMutationRequest = request;
      const controls = Array.from(els.clientProfilePane?.querySelectorAll('input, textarea, select, button') || []);
      if (els.clientSaveButton && !controls.includes(els.clientSaveButton)) controls.push(els.clientSaveButton);
      state.clientMutationControls = controls.map((control) => [control, control.disabled]);
      controls.forEach((control) => { control.disabled = true; });
      return {
        request,
        clientId,
        actorName: context.actorName,
        ownsRequest: () => state.clientMutationRequest === request && context.isCurrent(),
        isCurrent: () => state.clientMutationRequest === request
          && context.isCurrent()
          && String(state.clientsActiveId || '').trim() === clientId
          && (state.clientsProfileRequestSeq || 0) === profileRequestSeq,
      };
    }

    function finishClientMutation(context) {
      if (!context?.ownsRequest()) return false;
      state.clientMutationRequest = null;
      resetClientMutationControls();
      updateClientSaveButtonState();
      return true;
    }

    function resetClientMutationControls() {
      state.clientMutationControls?.forEach(([control, disabled]) => { control.disabled = disabled; });
      state.clientMutationControls = null;
    }

    // @include client_vehicle_mutations.js

    function syncDesktopClientProfile() {
      if (state.clientMutationRequest) return;
      const profile = state.clientsDesktopProfile;
      const displayedId = String(profile?.client?.id || '').trim();
      const selectedId = String(state.clientsActiveId || '').trim();
      const hasDraft = clientHasDraft();
      const needsSync = displayedId !== selectedId || profile !== state.clientsActiveProfile;
      if (profile && hasDraft && needsSync) {
        state.clientsProfileRequestSeq = (state.clientsProfileRequestSeq || 0) + 1;
        state.mobileClientProfileLoading = false;
        state.clientsActiveId = displayedId;
        state.clientsActiveProfile = profile;
        renderClientsList();
      } else if (selectedId && needsSync) {
        selectClient(selectedId);
      } else if (!selectedId && displayedId) {
        renderClientProfileEmptyState();
      }
    }

    async function openClientsModal() {
      if (!requireOperatorSession()) return;
      bindClientsUiEvents();
      if (els.clientsModal?.classList.contains('is-open')) return;
      syncDesktopClientProfile();
      if (state.clientsLoaded && !String(state.clientsQuery || '').trim()) {
        maybeOpenModal(els.clientsModal, true);
        if (!state.clients.length && !state.clientsActiveId && !state.clientsActiveProfile) renderClientProfileEmptyState();
        else if (!syncClientsListSelection()) renderClientsList();
        loadClients({ reopenRefresh: true });
        return;
      }
      if (!state.clients.length && !state.clientsActiveId && !state.clientsActiveProfile) renderClientProfileEmptyState();
      if (state.clientsLoaded && els.clientsList) els.clientsList.innerHTML = '<div class="empty">ЗАГРУЗКА КЛИЕНТОВ...</div>';
      maybeOpenModal(els.clientsModal, true);
      await loadClients({ openModal: false });
    }

    // @include client_profile_save.js

    function handleClientsListClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-client-id]');
      if (row instanceof HTMLElement) {
        if (state.clientMutationRequest) {
          setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ КЛИЕНТА.', true);
          return;
        }
        if (clientProfileSelectionPending(row.dataset.clientId, 30) || protectClientDraft()) return;
        selectClient(row.dataset.clientId);
      }
    }

    async function handleClientVehiclesClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (!clientDesktopSelectionMatches()) {
        event.preventDefault();
        return;
      }
      const editTarget = target.closest('[data-client-vehicle-edit]');
      if (editTarget instanceof HTMLElement) {
        event.preventDefault();
        startClientVehicleEditor(editTarget.dataset.clientVehicleEdit);
        return;
      }
      const cancelTarget = target.closest('[data-client-vehicle-cancel]');
      if (cancelTarget instanceof HTMLElement) {
        event.preventDefault();
        state.clientVehicleEditor = null;
        renderClientVehiclesList(activeClientVehicles());
        return;
      }
      const saveTarget = target.closest('[data-client-vehicle-save]');
      if (saveTarget instanceof HTMLElement) {
        event.preventDefault();
        await saveClientVehicleFromEditor(saveTarget.dataset.clientVehicleSave);
        return;
      }
      const deleteTarget = target.closest('[data-client-vehicle-delete]');
      if (deleteTarget instanceof HTMLElement) {
        event.preventDefault();
        if (protectClientDraft(true)) return;
        await deleteClientVehicle(deleteTarget.dataset.clientVehicleDelete);
      }
    }

    function bindClientsUiEvents() {
      if (state.clientsUiBound) return;
      els.clientsButton?.addEventListener('click', openClientsModal);
      els.clientNewButton?.addEventListener('click', resetClientForm);
      els.clientSaveButton?.addEventListener('click', saveClientProfile);
      els.clientPhoneAddButton?.addEventListener('click', addClientPhoneField);
      els.clientPhoneFields?.addEventListener('click', (event) => {
        const target = event.target;
        if (!(target instanceof HTMLElement)) return;
        const addTarget = target.closest('[data-client-phone-add]');
        if (addTarget instanceof HTMLElement) {
          event.preventDefault();
          addClientPhoneField();
          return;
        }
        const removeTarget = target.closest('[data-client-phone-remove]');
        if (removeTarget instanceof HTMLElement) {
          event.preventDefault();
          removeClientPhoneField(removeTarget.dataset.clientPhoneRemove);
        }
      });
      els.clientEmailAddButton?.addEventListener('click', addClientEmailField);
      els.clientEmailFields?.addEventListener('click', (event) => {
        const target = event.target;
        if (!(target instanceof HTMLElement)) return;
        const addTarget = target.closest('[data-client-email-add]');
        if (addTarget instanceof HTMLElement) {
          event.preventDefault();
          addClientEmailField();
          return;
        }
        const removeTarget = target.closest('[data-client-email-remove]');
        if (removeTarget instanceof HTMLElement) {
          event.preventDefault();
          removeClientEmailField(removeTarget.dataset.clientEmailRemove);
        }
      });
      els.clientVehicleAddButton?.addEventListener('click', () => startClientVehicleEditor('__new__'));
      els.clientVehiclesList?.addEventListener('click', handleClientVehiclesClick);
      els.clientsList?.addEventListener('click', handleClientsListClick);
      els.clientsSearchInput?.addEventListener('input', () => {
        const query = String(els.clientsSearchInput?.value || '').trim();
        window.clearTimeout(state.mobileClientsSearchTimer);
        state.mobileClientsSearchTimer = null;
        if (state.mobileMorePanel === 'clients') state.mobileClientsLoading = true;
        state.clientsQuery = query;
        state.clientsLoaded = false;
        state.clientsRequestSeq = (state.clientsRequestSeq || 0) + 1;
        if (els.clientsMeta) els.clientsMeta.textContent = query ? 'ПОИСК ПО ВСЕМ КЛИЕНТАМ...' : 'ЗАГРУЗКА КРАТКОГО СПИСКА...';
        renderClientsList();
        window.clearTimeout(state.clientsSearchTimer);
        state.clientsSearchTimer = window.setTimeout(() => loadClients({ openModal: false }), 160);
      });
      els.clientTypeInput?.addEventListener('change', () => {
        if (els.clientRequisitesDetails) els.clientRequisitesDetails.open = ['ip', 'ooo', 'company'].includes(els.clientTypeInput.value);
        updateClientSaveButtonState();
      });
      els.clientProfilePane?.addEventListener('input', handleClientFormChange);
      els.clientProfilePane?.addEventListener('change', handleClientFormChange);
      state.clientsUiBound = true;
    }

    function clearClientSuggestionResults() {
      state.clientSuggestions = [];
      state.clientSuggestionFocusIndex = -1;
      state.clientSuggestionQuery = '';
      if (els.clientMatchPanel) els.clientMatchPanel.classList.remove('is-visible');
      if (els.clientMatchList) els.clientMatchList.innerHTML = '';
    }

    function cancelObsoleteClientSuggestionRequests(candidates = []) {
      const queries = new Set(candidates.map(candidate => candidate.query));
      const needed = new Set(candidates.map(({query}) => state.clientSuggestionRequests.get(query)?.controller));
      for (const [query, request] of state.clientSuggestionRequests) {
        if (queries.has(query)) continue;
        state.clientSuggestionRequests.delete(query);
        if (!needed.has(request.controller)) request.controller.abort();
      }
    }

    function hideClientSuggestions({ preserveSignature = false } = {}) {
      state.clientSuggestionGeneration++;
      if (!preserveSignature) state.clientSuggestionSignature = null;
      window.clearTimeout(state.clientSuggestTimer);
      state.clientSuggestTimer = null;
      cancelObsoleteClientSuggestionRequests();
      state.clientSuggestionProfiles = {};
      clearClientSuggestionResults();
    }

    function clientSuggestionVehicleText(client) {
      const vehicles = Array.isArray(client?.vehicles_preview) ? client.vehicles_preview : [];
      const warning = clientHasUnverifiedLinks(client) ? ' · СВЯЗИ АВТО НЕ ПОДТВЕРЖДЕНЫ' : '';
      if (!vehicles.length) return 'АВТОМОБИЛИ НЕ УКАЗАНЫ' + warning;
      const visible = vehicles.slice(0, 2).map((vehicle) => {
        const vehicleName = String(vehicle?.vehicle || 'Автомобиль').trim();
        const identity = [vehicle?.license_plate, vehicle?.vin].filter(Boolean).join(' · ');
        return identity ? (vehicleName + ' · ' + identity) : vehicleName;
      });
      const total = finiteNonNegativeNumber(client?.stats?.vehicles_total, vehicles.length);
      if (total > visible.length) visible.push('+' + (total - visible.length) + ' авто');
      return visible.join(' / ') + warning;
    }

    function clientSuggestionVehicles(client) {
      const profile = state.clientSuggestionProfiles?.[client?.id] || null;
      const previewVehicles = Array.isArray(client?.vehicles_preview) ? client.vehicles_preview : [];
      return Array.isArray(profile?.vehicles) ? profile.vehicles : previewVehicles;
    }

    function vehicleMatchScoreForQuery(vehicle, query) {
      const normalizedQuery = normalizeClientSearchText(query);
      const compactQuery = normalizedQuery.replace(/[\W_]+/g, '');
      const digitsQuery = String(query || '').replace(/\D+/g, '');
      if (!normalizedQuery && !digitsQuery) return 0;
      const values = [
        vehicle?.vin,
        vehicle?.license_plate,
        vehicle?.registration_plate,
        vehicle?.body_number,
        vehicle?.chassis_number,
        vehicle?.vehicle,
        vehicle?.brand,
        vehicle?.model,
        vehicle?.year,
      ];
      let score = 0;
      values.forEach((value) => {
        const normalized = normalizeClientSearchText(value);
        const compact = normalized.replace(/[\W_]+/g, '');
        const digits = String(value || '').replace(/\D+/g, '');
        if (normalizedQuery && normalized === normalizedQuery) score += 20;
        else if (normalizedQuery && normalized.includes(normalizedQuery)) score += 8;
        if (compactQuery && compact === compactQuery) score += 18;
        else if (compactQuery && compact.includes(compactQuery)) score += 6;
        if (digitsQuery && digits && digits.includes(digitsQuery)) score += 10;
      });
      return score;
    }

    function clientSuggestionVehicleKey(vehicle) {
      const cardId = String(vehicle?.card_id || '').trim();
      if (cardId) return 'c:' + cardId;
      const id = String(vehicle?.id || '').trim();
      return id ? ('v:' + id) : '';
    }

    function clientSuggestionVehicleMergeKey(vehicle) {
      const stableKey = clientSuggestionVehicleKey(vehicle);
      if (stableKey) return stableKey;
      return [
        vehicle?.vehicle,
        vehicle?.brand,
        vehicle?.model,
        vehicle?.year,
        vehicle?.license_plate,
        vehicle?.registration_plate,
        vehicle?.vin,
        vehicle?.body_number,
        vehicle?.chassis_number,
      ].map((value) => normalizeClientSearchText(value)).filter(Boolean).join('|');
    }

    function compactClientSuggestionQuery(parts) {
      const values = (Array.isArray(parts) ? parts : [parts])
        .map((value) => String(value || '').trim())
        .filter(Boolean);
      const query = values.join(' ').replace(/\s+/g, ' ').trim();
      const digits = query.replace(/\D+/g, '');
      return query.length >= 3 || digits.length >= 3 ? query : '';
    }

    function clientNameFallbackQuery(value) {
      const parts = String(value || '').replace(/\s+/g, ' ').trim().split(/\s+/).filter((part) => part.length >= 3);
      return parts.length > 1 ? parts[0] : '';
    }

    function clientSuggestionProfileSignature(profile) {
      return JSON.stringify([
        profile.customer_name,
        profile.customer_phone,
        profile.display_name,
        profile.make_display,
        profile.model_display,
        profile.production_year,
        profile.vin,
        profile.registration_plate,
        profile.body_number,
        profile.chassis_number,
      ].map((value) => String(value || '').trim()));
    }

    function clientSuggestionContextSignature(profile) {
      return JSON.stringify([
        state.viewerStateGeneration, state.cardHydrationSeq, state.cardEditingGeneration,
        clientSuggestionProfileSignature(profile),
      ]);
    }

    function clientSuggestionQueryCandidates(profile) {
      const candidates = [];
      const seen = new Set();
      const add = (kind, parts) => {
        const query = compactClientSuggestionQuery(parts);
        const key = normalizeClientSearchText(query) + '|' + query.replace(/\D+/g, '');
        if (!query || seen.has(key)) return;
        seen.add(key);
        candidates.push({ kind, query });
      };
      add('client', [profile.customer_name, profile.customer_phone]);
      add('client-name', profile.customer_name);
      add('client-phone', profile.customer_phone);
      add('client-fallback', clientNameFallbackQuery(profile.customer_name));
      add('vehicle', [
        profile.display_name,
        profile.make_display,
        profile.model_display,
        profile.production_year,
        profile.vin,
        profile.registration_plate,
        profile.body_number,
        profile.chassis_number,
      ]);
      return candidates;
    }

    function mergeClientSuggestionPayload(current, next) {
      if (!current) return next;
      if (!next) return current;
      const merged = { ...current, ...next };
      const vehicles = [];
      const seen = new Set();
      const addVehicles = (items) => {
        (Array.isArray(items) ? items : []).forEach((vehicle) => {
          const key = clientSuggestionVehicleMergeKey(vehicle);
          if (key && seen.has(key)) return;
          if (key) seen.add(key);
          vehicles.push(vehicle);
        });
      };
      addVehicles(current.vehicles_preview);
      addVehicles(next.vehicles_preview);
      if (vehicles.length) merged.vehicles_preview = vehicles;
      if (current.stats || next.stats) {
        merged.stats = { ...(current.stats || {}), ...(next.stats || {}) };
        const totals = [current.stats?.vehicles_total, next.stats?.vehicles_total]
          .map((value) => finiteNumber(value, NaN))
          .filter((value) => Number.isFinite(value));
        if (totals.length) merged.stats.vehicles_total = Math.max(...totals);
      }
      return merged;
    }

    function mergeClientSuggestionResults(groups) {
      const clients = [];
      const indexes = new Map();
      (Array.isArray(groups) ? groups : []).forEach((group) => {
        (Array.isArray(group) ? group : []).forEach((client) => {
          const clientId = String(client?.id || '').trim();
          const key = clientId || (normalizeClientSearchText(clientDisplayName(client)) + '|' + compactPhoneLine(client));
          if (!key) return;
          if (indexes.has(key)) {
            const index = indexes.get(key);
            clients[index] = mergeClientSuggestionPayload(clients[index], client);
            return;
          }
          if (clients.length >= CARD_CLIENT_SUGGESTION_LIMIT) return;
          indexes.set(key, clients.length);
          clients.push(client);
        });
      });
      return clients;
    }

    function clientSuggestionVehicleHtml(client, vehicle) {
      const vehicleId = String(vehicle?.id || '').trim();
      const vehicleKey = clientSuggestionVehicleKey(vehicle);
      const exact = vehicleMatchScoreForQuery(vehicle, state.clientSuggestionQuery) >= 18;
      const label = String(vehicle?.vehicle || [vehicle?.brand, vehicle?.model, vehicle?.year].filter(Boolean).join(' ') || 'Автомобиль').trim();
      const meta = [vehicle?.license_plate, vehicle?.vin, vehicle?.body_number].filter(Boolean).join(' · ') || 'VIN / номер не указан';
      return '<button class="client-match-vehicle' + (exact ? ' is-exact' : '') + '" type="button" data-select-client-vehicle="' + escapeHtml(vehicleKey || vehicleId) + '" data-client-id="' + escapeHtml(client.id || '') + '">'
        + '<span class="client-match-vehicle__label">' + escapeHtml(exact ? ('ТОЧНОЕ СОВПАДЕНИЕ · ' + label) : label) + '</span>'
        + '<span class="client-match-vehicle__meta">' + escapeHtml(meta) + '</span>'
        + '</button>';
    }

    function profileHasVehicleIdentity(profile) {
      return Boolean([
        profile.display_name,
        profile.make_display,
        profile.model_display,
        profile.production_year,
        profile.vin,
        profile.registration_plate,
        profile.body_number,
      ].some((value) => String(value || '').trim()));
    }

    // @include card_client_creation.js

    async function createClientFromCardSuggestion() {
      const isCurrent = captureCardEditingContext();
      const profile = readVehicleProfileForm();
      const displayName = String(profile.customer_name || '').trim();
      const phone = String(profile.customer_phone || '').trim();
      const phones = normalizePhoneList([phone, ...(Array.isArray(profile.customer_phones) ? profile.customer_phones : [])]);
      try {
        const created = await createClientForCard(
          profile,
          {
            client_type: 'person',
            display_name: displayName || phone,
            phone: phones[0] || phone,
            phones,
          },
          { createVehicleFromCard: true },
        );
        if (!created || !isCurrent()) return;
        setStatus(state.editingId ? 'КЛИЕНТ СОЗДАН И ПРИВЯЗАН К КАРТОЧКЕ.' : 'КЛИЕНТ СОЗДАН И БУДЕТ ПРИВЯЗАН ПОСЛЕ СОХРАНЕНИЯ КАРТОЧКИ.', false);
      } catch (error) {
        if (isCurrent()) setStatus(error.message, true);
      }
    }

    function highlightedClientNameHtml(name, query) {
      const text = String(name || '').trim();
      const token = normalizeClientSearchText(query).split(/\s+/).find((part) => part.length >= 2) || '';
      if (!text || !token) return escapeHtml(text || 'КЛИЕНТ');
      const lowerText = normalizeClientSearchText(text);
      const index = lowerText.indexOf(token);
      if (index < 0) return escapeHtml(text);
      return escapeHtml(text.slice(0, index)) + '<mark>' + escapeHtml(text.slice(index, index + token.length)) + '</mark>' + escapeHtml(text.slice(index + token.length));
    }

    function renderClientSuggestions(clients, { query = '', showEmpty = false, searchFailed = false } = {}) {
      state.clientSuggestions = Array.isArray(clients) ? clients : [];
      state.clientSuggestionQuery = String(query || '').trim();
      if (state.clientSuggestionFocusIndex >= state.clientSuggestions.length) {
        state.clientSuggestionFocusIndex = state.clientSuggestions.length ? 0 : -1;
      }
      if (!els.clientMatchPanel || !els.clientMatchList) return;
      if (!state.clientSuggestions.length && !showEmpty && !searchFailed) {
        hideClientSuggestions();
        return;
      }
      els.clientMatchPanel.classList.add('is-visible');
      if (!state.clientSuggestions.length) {
        els.clientMatchList.innerHTML = searchFailed
          ? '<div class="client-match-empty" role="status">НЕ УДАЛОСЬ ПРОВЕРИТЬ КЛИЕНТА.<button class="btn btn--ghost client-match-create" type="button" data-retry-client-suggestions="true">ПОВТОРИТЬ ПОИСК</button></div>'
          : '<div class="client-match-empty">КЛИЕНТ НЕ НАЙДЕН.<button class="btn btn--ghost client-match-create" type="button" data-client-suggest-create="true">СОЗДАТЬ НОВОГО</button></div>';
        els.clientMatchList.querySelector('[data-retry-client-suggestions]')?.addEventListener('click', () => {
          scheduleClientSuggestionsForCard({ retry: true });
        });
        return;
      }
      els.clientMatchList.innerHTML = state.clientSuggestions.map((client, index) => {
        const fullProfileLoaded = Array.isArray(state.clientSuggestionProfiles?.[client?.id]?.vehicles);
        const vehicles = clientSuggestionVehicles(client);
        const visibleVehicles = fullProfileLoaded ? vehicles : vehicles.slice(0, 3);
        const total = finiteNonNegativeNumber(client?.stats?.vehicles_total, vehicles.length);
        const loadMore = !fullProfileLoaded && total > visibleVehicles.length
          ? '<button class="client-match-load" type="button" data-load-client-vehicles="' + escapeHtml(client.id || '') + '">ПОКАЗАТЬ ВСЕ АВТО (' + escapeHtml(String(total)) + ')</button>'
          : '';
        return '<div class="client-match-item' + (index === state.clientSuggestionFocusIndex ? ' is-active' : '') + '" data-client-suggestion="' + escapeHtml(client.id || '') + '">'
        + '<div class="client-match-item__name">' + highlightedClientNameHtml(clientDisplayName(client), state.clientSuggestionQuery) + '</div>'
        + '<div class="client-match-item__phone">' + escapeHtml(compactPhoneLine(client)) + '</div>'
        + '<div class="client-match-item__vehicles">' + escapeHtml(clientSuggestionVehicleText(client)) + '</div>'
        + '<div class="client-match-vehicles">'
        + visibleVehicles.map((vehicle) => clientSuggestionVehicleHtml(client, vehicle)).join('')
        + loadMore
        + '<button class="client-match-new-vehicle" type="button" data-select-client-new-vehicle="' + escapeHtml(client.id || '') + '">ЭТОТ КЛИЕНТ, НО НОВЫЙ АВТОМОБИЛЬ</button>'
        + '</div>'
        + '</div>';
      }).join('');
    }

    function requestClientSuggestionGroups(candidates) {
      const requests = state.clientSuggestionRequests;
      const missing = candidates.map(candidate => candidate.query).filter(query => !requests.has(query));
      if (missing.length) {
        const viewer = captureViewerRequestContext();
        const controller = new AbortController();
        const timer = window.setTimeout(() => controller.abort(), apiReadTimeoutMs());
        const read = body => api('/api/search_clients', {
          body: { ...body, limit: CARD_CLIENT_SUGGESTION_LIMIT }, signal: controller.signal, retryRead: false,
        });
        const body = missing.length === 1 ? { query: missing[0] } : { suggestion_queries: missing };
        const response = read(body).then(data => {
          if (missing.length === 1) return [data?.clients];
          // After a server rollback an open tab may receive an unfiltered list.
          // Discard it and repeat only the searches still owned by this viewer.
          if (data?.meta?.query === '' && Array.isArray(data.clients) && !('groups' in data)
            && viewer.isCurrent() && !controller.signal.aborted) {
            return Promise.all(missing.map(query => requests.get(query)?.controller === controller
              ? read({query}).then(result => result?.clients, () => null) : null));
          }
          return data?.groups;
        }).finally(() => {
          window.clearTimeout(timer);
          for (const query of missing) {
            if (requests.get(query)?.controller === controller) requests.delete(query);
          }
        });
        missing.forEach((query, index) => {
          const promise = response.then(groups => {
            if (!Array.isArray(groups) || groups.length !== missing.length || !Array.isArray(groups[index])) {
              throw new Error('СПИСОК КЛИЕНТОВ НЕ ПОДТВЕРЖДЁН.');
            }
            return groups[index];
          });
          requests.set(query, { controller, promise });
        });
      }
      return Promise.allSettled(candidates.map(candidate => requests.get(candidate.query).promise));
    }

    async function refreshClientSuggestionsForCard() {
      state.clientSuggestTimer = null;
      const generation = state.clientSuggestionGeneration;
      const viewerStateGeneration = state.viewerStateGeneration;
      const hydrationSeq = state.cardHydrationSeq;
      const editingGeneration = state.cardEditingGeneration;
      const isCurrent = () => state.clientSuggestionGeneration === generation
        && state.viewerStateGeneration === viewerStateGeneration && state.cardHydrationSeq === hydrationSeq
        && state.cardEditingGeneration === editingGeneration;
      // The debounce can expire after Save. Only a failed save in this draft still needs suggestions.
      if (state.cardSavePromise) {
        const saved = await state.cardSavePromise;
        if (saved || !isCurrent()) return;
      }
      const profile = readVehicleProfileForm();
      const queryCandidates = clientSuggestionQueryCandidates(profile);
      if (!queryCandidates.length) {
        hideClientSuggestions();
        return;
      }
      const profileSignature = clientSuggestionProfileSignature(profile);
      const displayQuery = queryCandidates[0]?.query || '';
      state.clientSuggestionQuery = displayQuery;
      const groups = await requestClientSuggestionGroups(queryCandidates);
      if (!isCurrent() || clientSuggestionProfileSignature(readVehicleProfileForm()) !== profileSignature) return;
      const successful = groups.filter(group => group.status === 'fulfilled');
      const clients = mergeClientSuggestionResults(successful.map(group => group.value));
      state.clientSuggestionFocusIndex = clients.length ? 0 : -1;
      const loadedProfiles = state.clientSuggestionProfiles || {};
      state.clientSuggestionProfiles = clients.reduce((profiles, client) => {
        const clientId = String(client?.id || '').trim();
        if (clientId && loadedProfiles[clientId]) profiles[clientId] = loadedProfiles[clientId];
        return profiles;
      }, {});
      const searchFailed = successful.length !== groups.length;
      renderClientSuggestions(clients, { query: displayQuery, showEmpty: !searchFailed, searchFailed });
    }

    function scheduleClientSuggestionsForCard({ retry = false } = {}) {
      const profile = readVehicleProfileForm();
      const signature = clientSuggestionContextSignature(profile);
      if (!retry && state.clientSuggestionSignature === signature) return;
      const candidates = clientSuggestionQueryCandidates(profile);
      if (!candidates.length) {
        hideClientSuggestions();
        return;
      }
      state.clientSuggestionSignature = signature;
      state.clientSuggestionGeneration++;
      window.clearTimeout(state.clientSuggestTimer);
      cancelObsoleteClientSuggestionRequests(candidates);
      clearClientSuggestionResults();
      state.clientSuggestTimer = window.setTimeout(refreshClientSuggestionsForCard, 450);
    }

    function applyClientSuggestionToVehicleProfile(client, vehicle = null, { createNewVehicle = false } = {}) {
      if (!client) return;
      state.pendingCardClientId = client.id || '';
      state.pendingCardClientVersion = client.updated_at || '';
      state.pendingCardClientVehicleId = createNewVehicle ? '' : String(vehicle?.id || '').trim();
      state.pendingCreateClientVehicleFromCard = Boolean(createNewVehicle);
      const profile = cloneVehicleProfile(state.vehicleProfileDraft || emptyVehicleProfile());
      const clientName = clientDisplayName(client);
      const phones = clientPhoneList(client);
      if (clientName) profile.customer_name = clientName;
      if (phones.length) {
        profile.customer_phone = phones[0];
        profile.customer_phones = phones;
      }
      const selectedVehicle = vehicle || {};
      if (!createNewVehicle && selectedVehicle) {
        if (selectedVehicle.vehicle) profile.display_name = selectedVehicle.vehicle;
        if (selectedVehicle.brand) profile.make_display = selectedVehicle.brand;
        if (selectedVehicle.model) profile.model_display = selectedVehicle.model;
        const selectedYear = normalizeVehicleNumber(selectedVehicle.year, { integer: true });
        const selectedMileage = normalizeVehicleNumber(selectedVehicle.mileage, { integer: true });
        if (selectedYear !== null && selectedYear >= 0) profile.production_year = selectedYear;
        if (selectedMileage !== null && selectedMileage >= 0) profile.mileage = selectedMileage;
        if (selectedVehicle.license_plate) profile.registration_plate = selectedVehicle.license_plate;
        if (selectedVehicle.vin) profile.vin = selectedVehicle.vin;
        if (selectedVehicle.body_number) profile.body_number = selectedVehicle.body_number;
        if (selectedVehicle.chassis_number) profile.chassis_number = selectedVehicle.chassis_number;
        if (selectedVehicle.engine_code) profile.engine_code = selectedVehicle.engine_code;
        if (selectedVehicle.engine_model) profile.engine_model = selectedVehicle.engine_model;
        if (selectedVehicle.gearbox_type) profile.gearbox_type = selectedVehicle.gearbox_type;
        if (selectedVehicle.gearbox_model) profile.gearbox_model = selectedVehicle.gearbox_model;
        if (selectedVehicle.drivetrain) profile.drivetrain = selectedVehicle.drivetrain;
      }
      applyVehicleProfileToForm(profile, { preserveStatus: true });
      if (!state.editingId && (vehicle || createNewVehicle)) {
        const name = String(state.vehicleProfileDraft?.display_name || '').trim();
        const make = String(vehicle?.brand || '').trim(), model = String(vehicle?.model || '').trim();
        state.vehicleSelectedNameBaseline = !createNewVehicle && name && name === [make, model].filter(Boolean).join(' ')
          ? { name, make, model } : null;
      }
    }

    async function loadClientSuggestionVehicles(clientId, operationContext = null) {
      const client = state.clientSuggestions.find((item) => item.id === clientId);
      if (!client) return false;
      const viewerStateGeneration = state.viewerStateGeneration;
      const hydrationSeq = state.cardHydrationSeq;
      const generation = state.clientSuggestionGeneration;
      const isCurrent = () => state.viewerStateGeneration === viewerStateGeneration
        && state.cardHydrationSeq === hydrationSeq
        && state.clientSuggestionGeneration === generation
        && (!operationContext || operationContext.isCurrent())
        && state.clientSuggestions.some((item) => item.id === clientId);
      window.clearTimeout(state.clientSuggestTimer);
      state.clientSuggestTimer = null;
      try {
        const data = await api('/api/get_client?client_id=' + encodeURIComponent(clientId) + '&order_limit=5');
        if (!isCurrent()) return false;
        if (!clientProfileReadValid(data, clientId, 5)) throw new Error('ПРОФИЛЬ КЛИЕНТА НЕ ПОДТВЕРЖДЁН.');
        state.clientSuggestionProfiles = { ...(state.clientSuggestionProfiles || {}), [clientId]: data };
        renderClientSuggestions(state.clientSuggestions, { query: state.clientSuggestionQuery, showEmpty: true });
        return true;
      } catch (error) {
        if (isCurrent()) setStatus(error.message, true);
        return false;
      }
    }

    function findClientSuggestionVehicle(vehicles, vehicleKey = '') {
      const normalizedKey = String(vehicleKey || '').trim();
      if (!normalizedKey) return null;
      return vehicles.find((vehicle) => clientSuggestionVehicleKey(vehicle) === normalizedKey) || null;
    }

    async function chooseClientSuggestion(clientId, vehicleKey = '', { createNewVehicle = false } = {}) {
      let client = state.clientSuggestions.find((item) => item.id === clientId);
      if (!client) return;
      if (!cardVehicleNumbersCanSave() || !cardVehicleTextCanSave()) return;
      const context = beginCardScopedRequest('cardClientMutationRequest', { allowNew: true });
      if (!context) return;
      setCardSaveInteractionLocked(true);
      try {
        const module = context.cardId ? await ensureBoardModule('card_save') : null;
        if (!context.isCurrent()) return;
        if (module) module.requireCardLinkSettled(context.cardId);
        if (vehicleKey && !state.clientSuggestionProfiles?.[clientId]) {
          if (!await loadClientSuggestionVehicles(clientId, context) || !context.isCurrent()) return;
        }
        const vehicles = clientSuggestionVehicles(client);
        let selectedVehicle = vehicleKey
          ? findClientSuggestionVehicle(vehicles, vehicleKey)
          : null;
        if (vehicleKey && !selectedVehicle) throw new Error('АВТОМОБИЛЬ НЕ НАЙДЕН В ПРОФИЛЕ КЛИЕНТА. ОБНОВИТЕ ДАННЫЕ.');
        if (selectedVehicle && (!String(selectedVehicle?.id || '').trim() || selectedVehicle?.card_id)) {
          selectedVehicle = await ensureStableClientSuggestionVehicle(clientId, selectedVehicle, context);
          if (!context.isCurrent() || !selectedVehicle?.id) return;
          client = state.clientSuggestions.find((item) => item.id === clientId);
          if (!client) return;
        }
        applyClientSuggestionToVehicleProfile(client, selectedVehicle, { createNewVehicle });
        hideClientSuggestions();
        if (context.cardId) {
          const linked = await module.linkActiveCardToClient(clientId, {
            clientVersion: client.updated_at,
            clientVehicleId: selectedVehicle?.id || '',
            createVehicleFromCard: createNewVehicle,
            context,
          });
          if (!context.isCurrent()) return;
          applyClientSuggestionToVehicleProfile(client, selectedVehicle, { createNewVehicle });
          state.pendingCardClientId = linked.card.client_id;
          state.pendingCardClientVehicleId = linked.card.client_vehicle_id;
          state.pendingCreateClientVehicleFromCard = false;
        } else {
          setStatus(createNewVehicle ? 'КЛИЕНТ ВЫБРАН, АВТОМОБИЛЬ БУДЕТ ДОБАВЛЕН.' : 'КЛИЕНТ И АВТОМОБИЛЬ ВЫБРАНЫ ДЛЯ НОВОЙ КАРТОЧКИ.', false);
        }
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        if (context.ownsRequest()) setCardSaveInteractionLocked(false);
        finishCardScopedRequest(context);
      }
    }

    function moveClientSuggestionFocus(delta) {
      if (!state.clientSuggestions.length) return;
      const length = state.clientSuggestions.length;
      state.clientSuggestionFocusIndex = (state.clientSuggestionFocusIndex + delta + length) % length;
      renderClientSuggestions(state.clientSuggestions, { query: state.clientSuggestionQuery, showEmpty: true });
    }

    async function handleClientSuggestionKeydown(event) {
      if (!els.clientMatchPanel?.classList.contains('is-visible')) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        hideClientSuggestions({ preserveSignature: true });
        return;
      }
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        moveClientSuggestionFocus(1);
        return;
      }
      if (event.key === 'ArrowUp') {
        event.preventDefault();
        moveClientSuggestionFocus(-1);
        return;
      }
      if (event.key === 'Enter' && state.clientSuggestionFocusIndex >= 0) {
        event.preventDefault();
        const client = state.clientSuggestions[state.clientSuggestionFocusIndex];
        if (client?.id) await chooseClientSuggestion(client.id);
      }
    }

    function archivedCardsTotal() {
      const metaTotal = finiteNumber(state.snapshot?.meta?.archived_cards_total, NaN);
      if (Number.isFinite(metaTotal) && metaTotal >= 0) return metaTotal;
      return Array.isArray(state.archiveCards) ? state.archiveCards.length : 0;
    }

    async function loadArchive(openModal = false, { force = false } = {}) {
      const viewerStateGeneration = state.viewerStateGeneration;
      if (state.archiveLoading) {
        const pending = state.archiveLoading;
        if (openModal) maybeOpenModal(els.archiveModal, true);
        await pending;
        return pending;
      }
      if (state.archiveLoaded && !force) {
        renderArchive();
        if (openModal) maybeOpenModal(els.archiveModal, true);
        return { cards: state.archiveCards };
      }
      if (openModal) maybeOpenModal(els.archiveModal, true);
      if (els.archiveList) {
        els.archiveList.innerHTML = '<div class="log-row__meta">ЗАГРУЗКА АРХИВА...</div>';
      }
      let archivePromise = null;
      archivePromise = (async () => {
        try {
          const data = await api('/api/list_archived_cards?limit=' + ARCHIVE_PREVIEW_LIMIT + '&compact=1');
          if (viewerStateGeneration !== state.viewerStateGeneration) return null;
          state.archiveCards = Array.isArray(data?.cards) ? data.cards : [];
          state.archiveLoaded = true;
          state.archiveLoading = null;
          renderArchive();
          return data;
        } catch (error) {
          if (viewerStateGeneration !== state.viewerStateGeneration) return null;
          if (els.archiveList) {
            els.archiveList.innerHTML = '<div class="log-row__meta">НЕ УДАЛОСЬ ЗАГРУЗИТЬ АРХИВ.</div>';
          }
          setStatus(error.message, true);
          return null;
        } finally {
          if (state.archiveLoading === archivePromise) state.archiveLoading = null;
        }
      })();
      state.archiveLoading = archivePromise;
      return archivePromise;
    }

    function currentPayrollMonthValue() {
      return businessDayKey().slice(0, 7);
    }

    let businessDateFormatter;
    function businessDateParts(date) {
      if (!businessDateFormatter) {
        const timeZone = document.querySelector('meta[name="business-timezone"]')?.content;
        const fields = {
          year: 'numeric', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
        };
        try {
          businessDateFormatter = new Intl.DateTimeFormat('en-US', { ...fields, timeZone });
        } catch {
          businessDateFormatter = new Intl.DateTimeFormat('en-US', fields);
        }
      }
      return Object.fromEntries(businessDateFormatter.formatToParts(date).map(({ type, value }) => [type, value]));
    }

    function businessDayKey(date = new Date()) {
      const parts = businessDateParts(date);
      return [parts.year.padStart(4, '0'), parts.month, parts.day].join('-');
    }

    function selectedEmployeeRecord() {
      return (state.employees || []).find((item) => item.id === state.activeEmployeeId) || null;
    }

    // @include employee_money_state.js
    // @include payroll_workspace.js

    async function runFullCardEnrichment() {
      if (!requireOperatorSession()) return;
      const card = state.activeCard && typeof state.activeCard === 'object'
        ? state.activeCard
        : null;
      const cardId = String(card?.id || state.editingId || '').trim();
      if (!cardId) {
        setStatus('ОТКРОЙ КАРТОЧКУ ДЛЯ AI-ОБОГАЩЕНИЯ.', true);
        return;
      }
      const context = beginCardScopedRequest('cardEnrichmentRequest');
      if (!context) return;
      state.agentTaskContext = context;
      try {
        if (els.cardAgentButton instanceof HTMLElement) {
          state.cardCleanupState = 'running';
          state.cardCleanupError = '';
          renderCardCleanupIndicator();
        }
        const data = await api('/api/run_full_card_enrichment', {
          method: 'POST',
          body: {
            card_id: context.cardId,
            actor_name: context.actorName,
            prompt: String(card?.ai_autofill_prompt || '').trim(),
            context_packet: buildAiFullCardEnrichmentContextPacket(),
          },
        });
        if (!context.isCurrent()) return;
        if (data?.card && String(data.card.id || '').trim() === context.cardId) {
          state.activeCard = data.card;
          if (els.cardModal?.classList.contains('is-open')) applyCardModalState(data.card);
        }
        const taskId = String(data?.meta?.task_id || '').trim();
        if (data?.meta?.launched) {
          setStatus('AI-ОБОГАЩЕНИЕ КАРТОЧКИ ЗАПУЩЕНО.', false);
        } else if (data?.meta?.already_running) {
          setStatus('AI-ОБОГАЩЕНИЕ УЖЕ ВЫПОЛНЯЕТСЯ.', false);
        } else if (data?.meta?.server_available === false) {
          setStatus('AI-АГЕНТ ПОКА НЕДОСТУПЕН.', true);
        } else {
          setStatus('AI-ОБОГАЩЕНИЕ ОТПРАВЛЕНО.', false);
        }
        state.cardCleanupState = data?.meta?.launched || data?.meta?.already_running ? 'running' : 'idle';
        state.cardCleanupError = '';
        renderCardCleanupIndicator();
        if (taskId) {
          state.agentTaskId = taskId;
          scheduleCardCleanupPolling(1200, context);
        } else {
          state.agentTaskContext = null;
          finishCardScopedRequest(context);
        }
      } catch (error) {
        if (!context.isCurrent()) return;
        state.cardCleanupState = 'error';
        state.cardCleanupError = error.message;
        renderCardCleanupIndicator();
        setStatus(error.message, true);
        state.agentTaskContext = null;
        finishCardScopedRequest(context);
      }
    }

    async function syncAgentTaskEffects(task, context = state.agentTaskContext) {
      if (!context?.isCurrent() || !task || task.status !== 'completed' || state.agentSyncedTaskId === task.id) return;
      state.agentSyncedTaskId = task.id;
      try {
        await refreshSnapshot(false);
      } catch (_) {}
      if (!context.isCurrent()) return;
      if (context.cardId && els.cardModal?.classList.contains('is-open')) {
        try {
          const data = await api('/api/get_card?card_id=' + encodeURIComponent(context.cardId));
          if (!context.isCurrent()) return;
          if (data?.card && String(data.card.id || '').trim() === context.cardId) {
            applyCardModalState(data.card);
          }
        } catch (_) {}
      }
    }

    async function reloadOperatorAdminUsers({ openModal = false, isCurrent = () => true } = {}) {
      await loadEmployeesReference({ referencesOnly: true });
      if (!isCurrent()) return null;
      return loadModalData('/api/list_operator_users', {
        openModal,
        modalEl: els.operatorAdminModal,
        isCurrent,
        onSuccess: (data) => {
          if (isCurrent()) renderOperatorUsers(data);
        },
      });
    }

    async function refreshOperatorAdminSurfaces({ openAdminModal = false, refreshProfile = false, viewerContext = null } = {}) {
      const context = viewerContext || captureViewerRequestContext();
      const requestSeq = (state.operatorAdminRequestSeq || 0) + 1;
      state.operatorAdminRequestSeq = requestSeq;
      const isCurrent = () => context.isCurrent() && state.operatorAdminRequestSeq === requestSeq;
      const tasks = [reloadOperatorAdminUsers({ isCurrent })];
      if (refreshProfile && isCurrent()) tasks.push(loadOperatorProfile({ fresh: true, afterChange: true }));
      await Promise.all(tasks);
      if (!isCurrent()) return false;
      if (openAdminModal) {
        setOperatorAdminTab();
        pushModal('operator-admin', els.operatorAdminModal);
      }
      return true;
    }

    async function openOperatorUserReport(username) {
      const context = captureViewerRequestContext();
      try {
        const data = await api('/api/get_operator_user_report?username=' + encodeURIComponent(username));
        if (!context.isCurrent()) return;
        const text = String(data?.text || '').trim();
        if (!text) {
          setStatus('ОТЧЁТ ПУСТ.', true);
          return;
        }
        openTextBlobWindow(text, data?.file_name || ('operator-report-' + username + '.txt'));
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      }
    }

    function handleAdminUsersListClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const reportUser = target.dataset.openOperatorReport;
      if (reportUser) {
        openOperatorUserReport(reportUser);
        return;
      }
      const editPermissionsUser = target.dataset.editOperatorPermissions;
      if (editPermissionsUser) {
        editOperatorUserPermissions(editPermissionsUser);
        return;
      }
      const bindUser = target.dataset.bindOperatorEmployee;
      if (bindUser) {
        openOperatorEmployeeBinding(bindUser);
        return;
      }
      const username = target.dataset.deleteOperatorUser;
      if (username) deleteOperatorUser(username);
    }

    async function openOperatorAdminModal() {
      bindOperatorAdminPermissionUi();
      setOperatorAdminTab();
      await refreshOperatorAdminSurfaces({ openAdminModal: true });
    }

    async function saveOperatorUser() {
      const context = beginOperatorUserSaveMutation();
      if (!context) return;
      syncOperatorUserSaveControl();
      try {
        const username = String(els.adminUserLogin.value || '').trim();
        const userKey = username.toUpperCase();
        const existingUser = (state.operatorUsers || []).find(
          (item) => String(item?.username || '').trim().toUpperCase() === userKey
        );
        const editingPermissions = Boolean(
          userKey
          && state.operatorPermissionEditorUsername === userKey
        );
        const payload = {
          username,
          password: els.adminUserPassword.value,
          source: 'ui',
        };
        if (editingPermissions || (!existingUser && (
          els.adminUserEmployeesCashboxesAccess?.checked || els.adminUserEmployeesReadAccess?.checked
        ))) {
          const canAccessEmployeesCashboxes = Boolean(els.adminUserEmployeesCashboxesAccess?.checked);
          const canReadEmployees = Boolean(els.adminUserEmployeesReadAccess?.checked);
          payload.permissions = [];
          payload.expected_permissions = editingPermissions
            ? [...(state.operatorPermissionEditorPermissions || [])]
            : [];
          if (canAccessEmployeesCashboxes) {
            payload.permissions.push(EMPLOYEES_CASHBOXES_ACCESS_PERMISSION);
          }
          if (!canAccessEmployeesCashboxes && canReadEmployees) {
            payload.permissions.push(EMPLOYEES_READ_ACCESS_PERMISSION);
          }
          if (canAccessEmployeesCashboxes && els.adminUserSalaryBalanceReset?.checked) {
            payload.permissions.push(SALARY_BALANCE_RESET_PERMISSION);
          }
        }
        await persistOperatorUserSave(payload, context);
      } catch (error) {
        if (context.isCurrent()) {
          setStatus(error.message, true);
          if (error.code === 'operator_user_conflict') {
            await refreshOperatorAdminSurfaces({ viewerContext: context.viewer });
          }
        }
      } finally {
        finishOperatorUserSaveMutation(context);
      }
    }

    // @include operator_admin_persistence.js

    async function deleteOperatorUser(username) {
      if (state.operatorDeleteRequest || state.operatorUserSaveRequest || state.operatorEmployeeBindingMutationRequest) return;
      if (!window.confirm('Удалить пользователя ' + username + '?')) return;
      const viewer = captureViewerRequestContext();
      const disabled = new Map();
      const request = {
        lock: () => {
          for (const control of els.operatorAdminModal?.querySelectorAll('button, input, select') || []) {
            if (!disabled.has(control)) disabled.set(control, control.disabled);
            control.disabled = true;
          }
        },
        release: () => disabled.forEach((value, control) => { control.disabled = value; }),
      };
      state.operatorDeleteRequest = request;
      const context = { request, viewer,
        isCurrent: () => state.operatorDeleteRequest === request && viewer.isCurrent() };
      request.lock();
      try {
        await persistOperatorUserDelete(username, context);
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        if (state.operatorDeleteRequest === request) {
          request.release();
          state.operatorDeleteRequest = null;
        }
      }
    }

    async function bootstrapOperatorSession() {
      updateOperatorButton();
      if (!state.operatorSessionToken) {
        openOperatorLoginModal();
        return;
      }
      // The snapshot can arrive first. Only renderOperatorProfile knows the actor and permissions.
      setOperatorLoginGateOpen(true);
      const viewer = captureViewerRequestContext();
      try {
        await loadOperatorProfile({ boardOnly: true });
      } catch (error) {
        if (!viewer.isCurrent()) return;
        openOperatorLoginModal();
        setOperatorLoginFeedback(error.message, { tone: 'error' });
        setStatus(error.message, true);
      }
    }

    function normalizeConnectionState(value) {
      const normalized = String(value || '').trim().toLowerCase();
      return ['online', 'pending', 'offline'].includes(normalized) ? normalized : '';
    }

    function connectionStateFromStatusText(text, isError = false) {
      const normalizedText = String(text || '').toUpperCase();
      if (normalizedText.includes('СОЕДИНЕНИЕ') || normalizedText.includes('ОЖИД')) return 'pending';
      if (normalizedText.includes('НЕТ СВЯЗИ') || normalizedText.includes('ПРОВЕРЬ СЕТЬ') || normalizedText.includes('HTTP ')) return 'offline';
      if (isError) return els.statusLine?.dataset.connection || 'online';
      return 'online';
    }

    function compactConnectionStatusText(text, connectionState) {
      const normalizedText = String(text || '').trim().toUpperCase();
      if (connectionState === 'offline') return 'НЕТ СВЯЗИ';
      if (connectionState === 'pending') return 'ОЖИДАНИЕ';
      if (normalizedText.includes('СЕРВЕР АКТИВЕН') || normalizedText.includes('СОЕДИНЕНИЕ')) return 'СВЯЗЬ ЕСТЬ';
      return String(text || '').trim();
    }

    function setStatus(text, isError = false, connectionState = '', source = '') {
      const nextConnectionState = normalizeConnectionState(connectionState) || connectionStateFromStatusText(text, isError);
      els.statusLine.textContent = compactConnectionStatusText(text, nextConnectionState);
      els.statusLine.dataset.connection = nextConnectionState;
      els.statusLine.dataset.tone = isError ? 'error' : 'normal';
      els.statusLine.dataset.source = source;
      renderMobileStatus();
    }

    function showConnectionPendingStatus() {
      setStatus('ОЖИДАНИЕ', false, 'pending');
    }

    function mobileViewOrder() {
      return operatorCanAccessEmployeesCashboxes()
        ? MOBILE_VIEW_ORDER
        : MOBILE_VIEW_ORDER.filter((item) => item !== 'cashboxes');
    }

    function normalizeMobileView(view) {
      const normalized = String(view || '').trim();
      const viewOrder = mobileViewOrder();
      return viewOrder.includes(normalized) ? normalized : viewOrder[0];
    }

    function mobileViewIndex(view) {
      const viewOrder = mobileViewOrder();
      const index = viewOrder.indexOf(normalizeMobileView(view));
      return index >= 0 ? index : 0;
    }

    function shiftMobileView(direction) {
      const delta = finiteNumber(direction);
      if (!delta) return;
      const viewOrder = mobileViewOrder();
      const currentIndex = mobileViewIndex(state.mobileView);
      const nextIndex = Math.max(0, Math.min(viewOrder.length - 1, currentIndex + (delta > 0 ? 1 : -1)));
      if (nextIndex === currentIndex) return;
      setMobileView(viewOrder[nextIndex]);
    }

    function mobileSwipeIgnoredTarget(target) {
      if (!(target instanceof HTMLElement)) return true;
      return Boolean(target.closest('input, textarea, select, button, a, [contenteditable="true"], .mobile-column-strip'));
    }

    function handleMobileShellTouchStart(event) {
      if (!state.mobileLite || !event?.touches || event.touches.length !== 1) return;
      if (mobileSwipeIgnoredTarget(event.target)) return;
      const touch = event.touches[0];
      state.mobileSwipe.active = true;
      state.mobileSwipe.startX = finiteNumber(touch.clientX);
      state.mobileSwipe.startY = finiteNumber(touch.clientY);
    }

    function handleMobileShellTouchEnd(event) {
      if (!state.mobileSwipe.active) return;
      state.mobileSwipe.active = false;
      const touch = event?.changedTouches?.[0];
      if (!touch) return;
      const deltaX = finiteNumber(touch.clientX) - finiteNumber(state.mobileSwipe.startX);
      const deltaY = finiteNumber(touch.clientY) - finiteNumber(state.mobileSwipe.startY);
      const absX = Math.abs(deltaX);
      const absY = Math.abs(deltaY);
      if (absX < 72 || absX < absY * 1.2) return;
      shiftMobileView(deltaX < 0 ? 1 : -1);
    }

    function renderMobileStatus() {
      if (!els.mobileStatusLine) return;
      const statusText = String(els.statusLine?.textContent || '').trim();
      const actorText = String(state.actor || '').trim();
      els.mobileStatusLine.textContent = statusText || (actorText ? 'ОПЕРАТОР: ' + actorText : 'СОЕДИНЕНИЕ...');
      if (els.mobileOperatorButton) {
        els.mobileOperatorButton.textContent = actorText || 'ОПЕРАТОР';
      }
    }

    function mobileCardTitle(card) {
      return String(card?.vehicle || card?.title || card?.heading || 'Карточка без названия').trim();
    }

    function emptyMobileCardDraft() {
      const columnId = String(state.snapshot?.columns?.[0]?.id || '').trim();
      return {
        id: '',
        vehicle: '',
        title: '',
        description: '',
        column: columnId,
        tags: [],
        tag_items: [],
        attachments: [],
        timer_state: 'inactive',
        timer_active: false,
        remaining_seconds: 0,
        deadline_total_seconds: 86400,
        vehicle_profile: emptyVehicleProfile(),
      };
    }

    function currentMobileCard() {
      if (state.mobileCardCreating) return state.mobileCard || emptyMobileCardDraft();
      const cardId = String(state.mobileCardId || '').trim();
      if (!cardId) return null;
      if (state.mobileCard?.id === cardId) return state.mobileCard;
      return snapshotCardById(cardId) || state.mobileCard || null;
    }

    function mobileCardColumnOptionsHtml(selectedColumnId) {
      const columns = Array.isArray(state.snapshot?.columns) ? state.snapshot.columns : [];
      if (!columns.length) return '<option value="">НЕТ КОЛОНОК</option>';
      const normalizedSelectedColumnId = String(selectedColumnId || '').trim();
      return columns.map((column) => {
        const columnId = String(column?.id || '').trim();
        const selected = columnId === normalizedSelectedColumnId ? ' selected' : '';
        return '<option value="' + escapeHtml(columnId) + '"' + selected + '>' + escapeHtml(column?.label || column?.title || 'Колонка') + '</option>';
      }).join('');
    }

    function normalizeMobileCardTab(tab) {
      const normalized = String(tab || '').trim();
      return MOBILE_CARD_TABS.includes(normalized) ? normalized : 'overview';
    }

    function renderMobileCardTabs() {
      const activeTab = normalizeMobileCardTab(state.mobileCardTab);
      state.mobileCardTab = activeTab;
      els.mobileCardTabs?.querySelectorAll('[data-mobile-card-tab]').forEach((button) => {
        const selected = button.getAttribute('data-mobile-card-tab') === activeTab;
        button.classList.toggle('is-active', selected);
        button.setAttribute('aria-selected', selected ? 'true' : 'false');
      });
      els.mobileCardDetail?.querySelectorAll('[data-mobile-card-page]').forEach((page) => {
        page.classList.toggle('is-active', page.getAttribute('data-mobile-card-page') === activeTab);
      });
    }

    function setMobileCardTab(tab) {
      state.mobileCardTab = normalizeMobileCardTab(tab);
      renderMobileCardTabs();
      if (state.mobileCardTab === 'journal' && state.mobileCardId) {
        loadMobileCardJournal();
      }
    }

    function handleMobileCardTabsClick(event) {
      const button = event.target instanceof HTMLElement ? event.target.closest('[data-mobile-card-tab]') : null;
      if (!button || !els.mobileCardTabs?.contains(button)) return;
      event.preventDefault();
      setMobileCardTab(button.getAttribute('data-mobile-card-tab'));
    }

    function clearMobileCardDetailDom() {
      els.mobileCardDetail?.querySelectorAll('[data-mobile-card-field], [data-mobile-vehicle-field]').forEach((field) => {
        field.value = '';
      });
      if (els.mobileCardColumnSelect) {
        els.mobileCardColumnSelect.replaceChildren();
        els.mobileCardColumnSelect.value = '';
      }
      if (els.mobileCardFileInput) els.mobileCardFileInput.value = '';
      for (const key of ['mobileCardDeadlineDays', 'mobileCardDeadlineHours']) {
        if (els[key]) els[key].value = '';
      }
      for (const key of [
        'mobileCardTitleLine', 'mobileCardDeadlinePreview', 'mobileCardFiles', 'mobileCardFileMeta',
        'mobileCardJournal', 'mobileCardJournalMeta',
      ]) if (els[key]) els[key].textContent = '';
      if (els.mobileCardSaveButton) els.mobileCardSaveButton.disabled = true;
      if (els.mobileCardJournalRefreshButton) els.mobileCardJournalRefreshButton.disabled = true;
    }

    function syncMobileCardEditorBusyState() {
      const busy = Boolean(state.mobileCardLoading || state.mobileCardSaving);
      els.mobileCardDetail?.querySelectorAll('[data-mobile-card-field], [data-mobile-vehicle-field]').forEach((field) => {
        field.disabled = busy;
      });
      for (const key of ['mobileCardColumnSelect', 'mobileCardDeadlineDays', 'mobileCardDeadlineHours']) {
        if (els[key]) els[key].disabled = busy;
      }
    }

    function renderMobileCardDetail() {
      if (!els.mobileCardDetail) return;
      const detailOpen = state.mobileCardCreating || Boolean(state.mobileCardId);
      const boardPanel = els.mobileCardDetail.closest('[data-mobile-panel="board"]');
      boardPanel?.classList.toggle('is-card-detail-open', detailOpen);
      els.mobileCardDetail.hidden = !detailOpen;
      if (els.mobileBoardColumns) els.mobileBoardColumns.hidden = detailOpen;
      if (!detailOpen) {
        clearMobileCardDetailDom();
        return;
      }
      renderMobileCardTabs();
      const card = currentMobileCard() || {};
      renderCardLinkWarning(card, els.mobileCardLinkWarning);
      const titleText = mobileCardTitle(card);
      if (els.mobileCardTitleLine) {
        els.mobileCardTitleLine.textContent = state.mobileCardLoading
          ? 'ЗАГРУЗКА...'
          : (state.mobileCardCreating && !String(card.vehicle || card.title || '').trim() ? 'НОВАЯ КАРТОЧКА' : titleText);
      }
      els.mobileCardDetail.querySelectorAll('[data-mobile-card-field]').forEach((field) => {
        const fieldName = field.getAttribute('data-mobile-card-field');
        if (fieldName === 'column') return;
        field.value = String(card?.[fieldName] || '');
      });
      const selectedColumnId = String(card?.column || state.snapshot?.columns?.[0]?.id || '').trim();
      if (els.mobileCardColumnSelect) {
        els.mobileCardColumnSelect.innerHTML = mobileCardColumnOptionsHtml(selectedColumnId);
        els.mobileCardColumnSelect.value = selectedColumnId;
      }
      renderMobileCardDeadline(card);
      renderMobileCardVehicleProfile(card);
      renderMobileCardFiles(card);
      renderMobileCardJournal();
      syncMobileCardEditorBusyState();
      if (els.mobileCardSaveButton) {
        const busy = state.mobileCardSaving || state.mobileCardLoading || state.mobileCardFilesBusy;
        els.mobileCardSaveButton.disabled = busy;
        els.mobileCardSaveButton.textContent = busy ? '...' : (state.mobileCardCreateAttempt ? 'ПРОВ.' : 'СОХР.');
      }
    }

    function mobileCardDeadlineInput(card) {
      const directDeadline = card?.deadline && typeof card.deadline === 'object' ? card.deadline : null;
      if (directDeadline) {
        const days = clampSignalPart('days', finiteNumber(directDeadline.days));
        const hours = clampSignalPart('hours', finiteNumber(directDeadline.hours));
        const minutes = Math.max(0, Math.min(59, finiteNumber(directDeadline.minutes)));
        const seconds = Math.max(0, Math.min(59, finiteNumber(directDeadline.seconds)));
        if ((days * 86400) + (hours * 3600) + (minutes * 60) + seconds > 0) {
          return { days, hours, minutes, seconds };
        }
      }
      const totalSeconds = finiteNumber(card.deadline_total_seconds ?? card.remaining_seconds, 86400);
      return secondsToParts(totalSeconds > 0 ? totalSeconds : 86400);
    }

    function renderMobileCardDeadline(card) {
      const parts = mobileCardDeadlineInput(card || {});
      if (els.mobileCardDeadlineDays) els.mobileCardDeadlineDays.value = String(clampSignalPart('days', parts.days));
      if (els.mobileCardDeadlineHours) els.mobileCardDeadlineHours.value = String(clampSignalPart('hours', parts.hours));
      syncMobileCardDeadlinePreview();
    }

    function mobileCardDeadlineFromUi(card) {
      const fallback = mobileCardDeadlineInput(card || {});
      if (!els.mobileCardDeadlineDays || !els.mobileCardDeadlineHours) return fallback;
      const fallbackTotal = (fallback.days * 86400) + (fallback.hours * 3600) + (fallback.minutes * 60) + fallback.seconds;
      const days = clampSignalPart('days', finiteNumber(els.mobileCardDeadlineDays?.value));
      const hours = clampSignalPart('hours', finiteNumber(els.mobileCardDeadlineHours?.value));
      const total = (days * 86400) + (hours * 3600);
      if (total > 0) return { days, hours, minutes: 0, seconds: 0 };
      if (fallbackTotal > 0) return fallback;
      return { days: 0, hours: 1, minutes: 0, seconds: 0 };
    }

    function syncMobileCardDeadlinePreview() {
      if (!els.mobileCardDeadlinePreview) return;
      const draft = mobileCardDeadlineFromUi(currentMobileCard() || {});
      const total = (draft.days * 86400) + (draft.hours * 3600) + (draft.minutes * 60) + draft.seconds;
      els.mobileCardDeadlinePreview.innerHTML = durationToMarkup(total, true);
    }

    function readMobileCardTags() {
      return normalizeDraftTags(currentMobileCard()?.tag_items || currentMobileCard()?.tags || []);
    }

    function mobileVehicleNumberFieldValue(fieldName, value) {
      if (fieldName === 'production_year' || fieldName === 'mileage') return normalizeVehicleNumber(value, { integer: true });
      return value === null || value === undefined ? '' : String(value).trim();
    }

    function renderMobileCardVehicleProfile(card) {
      if (!els.mobileCardVehicleProfile) return;
      const profile = cloneVehicleProfile(card?.vehicle_profile || {});
      els.mobileCardVehicleProfile.querySelectorAll('[data-mobile-vehicle-field]').forEach((field) => {
        const fieldName = field.getAttribute('data-mobile-vehicle-field');
        const value = profile[fieldName];
        field.value = value === null || value === undefined ? '' : String(value);
      });
    }

    function readMobileCardVehicleProfile(card) {
      const profile = cloneVehicleProfile(card?.vehicle_profile || {});
      const baseProfile = cloneVehicleProfile(card?.vehicle_profile || {});
      const manualFields = new Set(profile.manual_fields || []);
      const autofilledFields = new Set(profile.autofilled_fields || []);
      const tentativeFields = new Set(profile.tentative_fields || []);
      const fieldSources = profile.field_sources && typeof profile.field_sources === 'object' ? profile.field_sources : {};
      els.mobileCardVehicleProfile?.querySelectorAll('[data-mobile-vehicle-field]').forEach((field) => {
        const fieldName = field.getAttribute('data-mobile-vehicle-field');
        const rawValue = field.value;
        const nextValue = mobileVehicleNumberFieldValue(fieldName, rawValue);
        const previousValue = baseProfile[fieldName];
        profile[fieldName] = nextValue;
        if (String(nextValue ?? '') !== String(previousValue ?? '')) {
          manualFields.add(fieldName);
          autofilledFields.delete(fieldName);
          tentativeFields.delete(fieldName);
          fieldSources[fieldName] = 'mobile_ui';
        }
      });
      profile.customer_phones = normalizePhoneList([profile.customer_phone, ...baseProfile.customer_phones.slice(1)]);
      profile.customer_phone = profile.customer_phones[0] || '';
      const displayName = String(profile.display_name || '').trim();
      const unchangedDisplayName = Boolean(card?.id) && displayName === String(baseProfile.display_name || '').trim();
      if (unchangedDisplayName) {
        profile.display_name = [baseProfile.make_display, baseProfile.model_display].filter(Boolean).join(' ').trim();
      } else if (displayName) {
        const displayParts = splitVehicleDisplayName(displayName, profile.production_year);
        profile.make_display = displayParts.make_display;
        profile.model_display = displayParts.model_display;
        if (manualFields.has('display_name')) {
          manualFields.add('make_display');
          manualFields.add('model_display');
          fieldSources.make_display = fieldSources.display_name || 'mobile_ui';
          fieldSources.model_display = fieldSources.display_name || 'mobile_ui';
        }
      }
      profile.manual_fields = Array.from(manualFields).sort();
      profile.autofilled_fields = Array.from(autofilledFields).sort();
      profile.tentative_fields = Array.from(tentativeFields).sort();
      profile.field_sources = fieldSources;
      const warnings = Array.isArray(profile.warnings) ? profile.warnings.filter((item) => item !== 'VIN требует ручной проверки.') : [];
      if (vinLooksSuspicious(profile.vin)) warnings.push('VIN требует ручной проверки.');
      profile.warnings = warnings;
      return cloneVehicleProfile(profile);
    }

    function mobileCardAttachmentDownloadPath(cardId, attachmentId) {
      return attachmentDownloadPath(cardId, attachmentId);
    }

    function mobileCardAttachmentRows(card) {
      const cardId = String(card?.id || state.mobileCardId || '').trim();
      if (!cardId) {
        return '<div class="mobile-empty">СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ.</div>';
      }
      if (state.mobileCardLoading) {
        return '<div class="mobile-empty">ФАЙЛЫ ЗАГРУЖАЮТСЯ...</div>';
      }
      const attachments = Array.isArray(card?.attachments) ? card.attachments.filter((item) => !item?.removed) : [];
      if (!attachments.length) {
        return '<div class="mobile-empty">ФАЙЛОВ НЕТ.</div>';
      }
      return attachments.map((item) => {
        const attachmentId = String(item?.id || '').trim();
        const fileName = String(item?.file_name || item?.name || 'Вложение').trim() || 'Вложение';
        const existsOnDisk = attachmentExistsOnDisk(item);
        const metaParts = [];
        if (item?.created_at) metaParts.push(formatDate(item.created_at));
        if (item?.size_bytes !== undefined) metaParts.push(formatBytes(item.size_bytes ?? 0));
        const metaText = metaParts.join(' · ') || 'ФАЙЛ КАРТОЧКИ';
        const removeDisabledAttr = state.mobileCardFilesBusy || state.mobileCardSaving ? ' disabled' : '';
        const downloadUrl = withAccessToken(mobileCardAttachmentDownloadPath(cardId, attachmentId));
        const downloadControl = existsOnDisk
          ? '<a class="mobile-action mobile-action--ghost" href="' + escapeHtml(downloadUrl) + '" data-mobile-card-file-id="' + escapeHtml(attachmentId) + '">СКАЧАТЬ</a>'
          : '<button class="mobile-action mobile-action--ghost" type="button" disabled>СКАЧАТЬ</button>';
        const missingNote = existsOnDisk
          ? ''
          : '<div class="mobile-card-file-row__missing">Файл отсутствует на диске сервера.</div>';
        return '<div class="mobile-card-file-row' + (existsOnDisk ? '' : ' is-missing') + '" data-mobile-card-file-id="' + escapeHtml(attachmentId) + '">'
          + '<div class="mobile-card-file-row__top"><strong>' + escapeHtml(fileName) + '</strong><span>' + escapeHtml(metaText) + '</span></div>'
          + missingNote
          + '<div class="mobile-card-file-row__actions">'
            + downloadControl
            + '<button class="mobile-action mobile-action--expense" type="button" data-mobile-card-remove-file="' + escapeHtml(attachmentId) + '"' + removeDisabledAttr + '>УДАЛИТЬ</button>'
          + '</div>'
        + '</div>';
      }).join('');
    }

    function renderMobileCardFiles(card) {
      if (!els.mobileCardFiles) return;
      const attachments = Array.isArray(card?.attachments) ? card.attachments.filter((item) => !item?.removed) : [];
      const canUpload = Boolean(card?.id) && !state.mobileCardLoading
        && !state.mobileCardSaving && !state.mobileCardFilesBusy;
      els.mobileCardFiles.innerHTML = mobileCardAttachmentRows(card || {});
      if (els.mobileCardFileMeta) {
        els.mobileCardFileMeta.textContent = state.mobileCardFilesBusy
          ? '...'
          : String(attachments.length);
      }
      if (els.mobileCardFileInput) {
        els.mobileCardFileInput.disabled = !canUpload;
      }
      if (els.mobileCardFileAddButton) {
        els.mobileCardFileAddButton.disabled = !canUpload;
        els.mobileCardFileAddButton.textContent = state.mobileCardFilesBusy ? 'ЗАГРУЗКА...' : 'ДОБАВИТЬ ФАЙЛ';
      }
    }

    function applyMobileCardFromFullCard(card, fallbackCardId = '') {
      const cardId = String(card?.id || fallbackCardId || state.mobileCardId || '').trim();
      if (!cardId || !card) return null;
      state.mobileCard = card;
      state.mobileCardId = cardId;
      state.activeCard = card;
      state.activeCardIsFull = true;
      state.editingId = cardId;
      state.pendingCardClientId = card?.client_id || '';
      cacheFullCard(card);
      applySavedCardLocalPatch(card);
      refreshRepairOrderEntry(card);
      return card;
    }

    function mobileCardEditableFieldsMatch(before, after) {
      if (!mobileCardHasRequiredFields(before) || !mobileCardHasRequiredFields(after)) return false;
      return ['id', 'title', 'description', 'vehicle', 'vehicle_raw', 'column', 'tags', 'tag_items',
        'vehicle_profile', 'deadline_timestamp', 'deadline_total_seconds', 'timer_state', 'client_id', 'client_vehicle_id', 'archived']
        .every((key) => Object.prototype.hasOwnProperty.call(before, key)
          && Object.prototype.hasOwnProperty.call(after, key)
          && JSON.stringify(before[key]) === JSON.stringify(after[key]));
    }

    async function refreshMobileCardFiles(context = captureMobileCardContext()) {
      const cardId = String(context?.cardId || '').trim();
      if (!cardId) return null;
      state.fullCardCache.delete(cardId);
      const data = await api('/api/get_card?card_id=' + encodeURIComponent(cardId));
      if (!context.isCurrent()) return null;
      const card = data?.card ? { ...data.card, read_warnings: Array.isArray(data.read_warnings) ? data.read_warnings.slice() : [] } : null;
      if (!mobileCardHasRequiredFields(card) || card.id !== cardId || !Array.isArray(card.attachments)) throw new Error('НЕ ПОДТВЕРЖДЕНО СОСТОЯНИЕ КАРТОЧКИ.');
      if (context.filesReadbackMatches && (card.attachments.some(a => typeof a.id !== 'string' || !a.id || a.id !== a.id.trim() || typeof a.removed !== 'boolean') || !context.filesReadbackMatches(card))) throw new Error('СПИСОК ФАЙЛОВ НЕ ПОДТВЕРЖДЕН.');
      const previous = currentMobileCard();
      let updatedCard;
      if (!mobileCardEditableFieldsMatch(previous, card)) {
        state.mobileCardWriteVerificationPending.add(cardId);
        updatedCard = { ...previous, attachments: card.attachments,
          read_warnings: Array.from(new Set([...(previous.read_warnings || []), ...card.read_warnings])) };
        state.mobileCard = updatedCard;
      } else {
        updatedCard = applyMobileCardFromFullCard(card, cardId);
      }
      renderCardLinkWarning(updatedCard, els.mobileCardLinkWarning);
      renderMobileCardFiles(updatedCard || currentMobileCard() || {});
      return updatedCard;
    }

    function bindFilePicker(input, captureOwner, upload) {
      if (!input) return;
      // The native chooser can outlive the card, draft or operator session.
      let ownsPicker = null;
      input.addEventListener('click', () => { ownsPicker = captureOwner(); });
      input.addEventListener('cancel', () => { ownsPicker = null; });
      input.addEventListener('change', () => {
        const isCurrent = ownsPicker;
        ownsPicker = null;
        if (isCurrent && !isCurrent()) {
          input.value = '';
          return;
        }
        upload(input.files);
      });
    }

    function openMobileCardFilePicker() {
      const cardId = String(state.mobileCardId || '').trim();
      if (!cardId) return setStatus('СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ.', true);
      if (state.mobileCardLoading) return setStatus('ДОЖДИТЕСЬ ЗАГРУЗКИ КАРТОЧКИ.', true);
      if (state.mobileCardSaving || state.mobileCardFilesBusy) return;
      els.mobileCardFileInput?.click();
    }

    async function uploadMobileCardFiles() {
      const cardId = String(state.mobileCardId || '').trim();
      const selectedFiles = Array.from(els.mobileCardFileInput?.files || []).filter(Boolean);
      if (!selectedFiles.length || state.mobileCardSaving || state.mobileCardFilesBusy) return;
      if (!cardId) {
        if (els.mobileCardFileInput) els.mobileCardFileInput.value = '';
        return setStatus('СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ.', true);
      }
      const context = captureMobileCardContext();
      const filesRequest = {};
      state.mobileCardFilesRequest = filesRequest;
      const isCurrent = () => state.mobileCardFilesRequest === filesRequest && context.isCurrent();
      state.mobileCardFilesBusy = true;
      renderMobileCardFiles(currentMobileCard() || {});
      let attemptedWrites = 0;
      let completedWrites = 0;
      let effect = null, guard = null;
      const receipts = [];
      try {
        guard = await ensureBoardModule('card_save');
        if (!isCurrent()) return null;
        const initialIds = guard.cardFileUploadInitialIds(currentMobileCard(), cardId);
        const normalizedFiles = selectedFiles.map((file) => normalizeUploadableAttachmentFile(file));
        for (const file of normalizedFiles) {
          const buffer = await file.arrayBuffer();
          if (!isCurrent()) return null;
          const base64 = arrayBufferToBase64(buffer);
          if (!effect) effect = guard.beginCardFileUpload(cardId);
          attemptedWrites += 1;
          const data = await api('/api/add_card_attachment', {
            method: 'POST',
            body: {
              card_id: cardId,
              actor_name: context.actorName,
              source: 'ui',
              file_name: file.name,
              mime_type: normalizeAttachmentMimeType(file.type) || attachmentMimeTypeFromExtension(attachmentExtension(file.name)) || 'application/octet-stream',
              content_base64: base64,
            },
          });
          const receipt = guard.cardFileUploadReceipt(data, cardId, initialIds, receipts);
          if (!receipt) throw new Error('СЕРВЕР НЕ ПОДТВЕРДИЛ СОХРАНЕНИЕ ФАЙЛА.');
          if (!isCurrent()) return null;
          receipts.push(receipt);
          completedWrites += 1;
        }
        await refreshMobileCardFiles({ cardId, isCurrent, filesReadbackMatches: (card) => receipts.every((id) => findCardAttachment(card, id)?.removed === false) });
        if (!isCurrent()) return null;
        if (!guard.finishCardFileUpload(effect)) throw new Error('НЕ УДАЛОСЬ СНЯТЬ ЗАЩИТУ ЗАГРУЗКИ. ПОВТОР ОСТАНОВЛЕН.');
        await refreshSnapshot(true);
        if (!isCurrent()) return null;
        setStatus(normalizedFiles.length > 1 ? 'ФАЙЛЫ ЗАГРУЖЕНЫ.' : 'ФАЙЛ ЗАГРУЖЕН.', false);
        return normalizedFiles.length;
      } catch (error) {
        if (!isCurrent()) return null;
        if (effect && !completedWrites && guard.cardFileUploadErrorIsDefinite(error)) guard.finishCardFileUpload(effect);
        let reconciled = false;
        if (attemptedWrites && !guard.cardFileUploadIsActive(effect)) {
          try {
            reconciled = Boolean(await refreshMobileCardFiles({ cardId, isCurrent }));
            if (isCurrent()) await refreshSnapshot(true);
          } catch (_) {
            reconciled = false;
          }
        }
        if (!isCurrent()) return null;
        const progress = completedWrites
          ? (' СОХРАНЕНО: ' + completedWrites + ' ИЗ ' + selectedFiles.length + '.')
          : '';
        const retryWarning = guard?.cardFileUploadIsActive(effect)
          ? ' ПРОВЕРЬТЕ ФАЙЛЫ; ПОВТОР ОСТАНОВЛЕН.'
          : (attemptedWrites && !reconciled ? ' ПРОВЕРЬТЕ СПИСОК ПЕРЕД ПОВТОРНОЙ ЗАГРУЗКОЙ.' : '');
        setStatus(error.message + progress + retryWarning, true);
        return null;
      } finally {
        if (state.mobileCardFilesRequest === filesRequest && context.isCurrent()) {
          state.mobileCardFilesRequest = null;
          state.mobileCardFilesBusy = false;
          if (els.mobileCardFileInput) els.mobileCardFileInput.value = '';
          renderMobileCardFiles(currentMobileCard() || {});
          if (state.mobileCardWriteVerificationPending.has(cardId)) {
            if (els.mobileCardSaveButton) els.mobileCardSaveButton.disabled = true;
            setStatus('КАРТОЧКА ИЗМЕНИЛАСЬ. ПРОВЕРЬТЕ ЧЕРНОВИК И ОТКРОЙТЕ ЕЁ ЗАНОВО.', true);
          }
        }
      }
    }

    async function removeMobileCardFile(attachmentId) {
      const cardId = String(state.mobileCardId || '').trim();
      const normalizedAttachmentId = String(attachmentId || '').trim();
      if (!cardId || !normalizedAttachmentId || state.mobileCardSaving || state.mobileCardFilesBusy) return;
      const context = captureMobileCardContext();
      const filesRequest = {};
      state.mobileCardFilesRequest = filesRequest;
      const isCurrent = () => state.mobileCardFilesRequest === filesRequest && context.isCurrent();
      state.mobileCardFilesBusy = true;
      renderMobileCardFiles(currentMobileCard() || {});
      const readContext = { cardId, isCurrent, filesReadbackMatches: (card) => attachmentRemovalConfirmed(card, normalizedAttachmentId) };
      let writeAccepted = false;
      try {
        await api('/api/remove_card_attachment', {
          method: 'POST',
          body: { card_id: cardId, attachment_id: normalizedAttachmentId, actor_name: context.actorName, source: 'ui' },
        });
        writeAccepted = true;
        if (!isCurrent()) return null;
        await refreshMobileCardFiles(readContext);
        if (!isCurrent()) return null;
        await refreshSnapshot(true);
        if (!isCurrent()) return null;
        setStatus('ФАЙЛ УДАЛЁН.', false);
        return true;
      } catch (error) {
        if (!isCurrent()) return null;
        let updatedCard = null;
        try {
          updatedCard = await refreshMobileCardFiles(readContext);
          if (isCurrent()) await refreshSnapshot(true);
        } catch (_) {
          updatedCard = null;
        }
        if (!isCurrent()) return null;
        if (!writeAccepted && attachmentRemovalRejected(error)) {
          setStatus(error.message, true);
          return null;
        }
        if (updatedCard && attachmentRemovalConfirmed(updatedCard, normalizedAttachmentId)) {
          setStatus('ПРИ ПРОВЕРКЕ ФАЙЛ ОТМЕЧЕН УДАЛЁННЫМ.', false);
          return true;
        }
        setStatus('РЕЗУЛЬТАТ УДАЛЕНИЯ НЕ ОПРЕДЕЛЕН. ОБНОВИТЕ КАРТОЧКУ.', true);
        return null;
      } finally {
        if (state.mobileCardFilesRequest === filesRequest && context.isCurrent()) {
          state.mobileCardFilesRequest = null;
          state.mobileCardFilesBusy = false;
          renderMobileCardFiles(currentMobileCard() || {});
          if (state.mobileCardWriteVerificationPending.has(cardId)) {
            if (els.mobileCardSaveButton) els.mobileCardSaveButton.disabled = true;
            setStatus('КАРТОЧКА ИЗМЕНИЛАСЬ. ПРОВЕРЬТЕ ЧЕРНОВИК И ОТКРОЙТЕ ЕЁ ЗАНОВО.', true);
          }
        }
      }
    }

    function resetMobileCardJournal() {
      state.mobileCardJournalRequest = null;
      state.mobileCardJournalPayload = null;
      state.mobileCardJournalLoadedFor = '';
      state.mobileCardJournalLimit = CARD_JOURNAL_INITIAL_LIMIT;
      state.mobileCardJournalLoading = false;
    }

    function mobileCardJournalEntryHtml(entry) {
      const details = renderCardJournalDetails(entry);
      const detailHtml = details.inlineHtml || details.blockHtml
        ? '<div class="mobile-card-journal-row__details">' + details.inlineHtml + details.blockHtml + '</div>'
        : '';
      const sourceLabel = String(entry?.source_label || '').trim();
      const actorParts = [
        cardJournalActorName(entry),
        sourceLabel,
      ].filter(Boolean);
      return '<article class="mobile-card-journal-row' + (entry?.has_deletion ? ' mobile-card-journal-row--deletion' : '') + '" data-mobile-card-journal-row="' + escapeHtml(entry?.id || entry?.event_id || entry?.timestamp || '') + '">'
        + '<div class="mobile-card-journal-row__top">'
          + '<span class="mobile-card-journal-row__time">' + escapeHtml(entry?.time_short || formatJournalTime(entry?.business_timestamp || entry?.timestamp) || '—') + '</span>'
          + '<div class="mobile-card-journal-row__action">' + escapeHtml(cardJournalActionLabel(entry)) + '</div>'
        + '</div>'
        + '<div class="mobile-card-journal-row__actor">' + escapeHtml(actorParts.join(' · ') || 'СИСТЕМА') + '</div>'
        + detailHtml
      + '</article>';
    }

    function mobileCardJournalRows(payload) {
      const data = payload || {};
      const entries = cardJournalEntriesFromPayload(data);
      const days = buildCardJournalDays(entries, data.days);
      if (!entries.length && !days.length) return '<div class="mobile-empty">ЖУРНАЛ ПУСТ.</div>';
      return days.map((day) => {
        const dayEntries = Array.isArray(day?.entries) ? day.entries : [];
        return '<section class="mobile-card-journal-day" data-mobile-card-journal-day="' + escapeHtml(day?.key || '') + '">'
          + '<div class="mobile-card-journal-day__label">' + escapeHtml(day?.label || day?.key || 'без даты') + '</div>'
          + dayEntries.map(mobileCardJournalEntryHtml).join('')
        + '</section>';
      }).join('');
    }

    function mobileCardJournalMetaText(payload) {
      if (state.mobileCardJournalLoading) return '...';
      const data = payload || {};
      const entries = cardJournalEntriesFromPayload(data);
      const meta = data.meta || {};
      const totals = data.totals || {};
      const returned = finiteNumber(totals.count ?? meta.events_returned ?? entries.length ?? 0);
      const total = finiteNumber(meta.events_total, returned);
      return returned === total ? String(total) : (returned + '/' + total);
    }

    function renderMobileCardJournal() {
      if (!els.mobileCardJournal) return;
      const payload = state.mobileCardJournalPayload || { entries: [], meta: {} };
      const meta = payload.meta || {};
      const entries = cardJournalEntriesFromPayload(payload);
      const total = finiteNumber(meta.events_total, entries.length);
      const currentLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(1, finiteNumber(meta.limit ?? state.mobileCardJournalLimit, CARD_JOURNAL_INITIAL_LIMIT)));
      const nextLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, total || CARD_JOURNAL_MAX_LIMIT, currentLimit + CARD_JOURNAL_LIMIT_STEP);
      const hasMore = Boolean(meta.has_more) && nextLimit > currentLimit;
      els.mobileCardJournal.innerHTML = state.mobileCardJournalLoading
        ? '<div class="mobile-empty">ЖУРНАЛ ЗАГРУЖАЕТСЯ...</div>'
        : (mobileCardJournalRows(payload)
          + (hasMore ? '<button class="mobile-action mobile-action--ghost mobile-card-journal__more" type="button" data-mobile-card-journal-more="' + nextLimit + '">ПОКАЗАТЬ ЕЩЁ</button>' : ''));
      if (els.mobileCardJournalMeta) {
        els.mobileCardJournalMeta.textContent = mobileCardJournalMetaText(payload);
      }
      if (els.mobileCardJournalRefreshButton) {
        els.mobileCardJournalRefreshButton.disabled = state.mobileCardJournalLoading || !state.mobileCardId;
      }
    }

    async function loadMobileCardJournal({ force = false, limit = state.mobileCardJournalLimit } = {}) {
      const cardId = String(state.mobileCardId || '').trim();
      if (!cardId) {
        renderMobileCardJournal();
        return null;
      }
      const normalizedLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(1, finiteNumber(limit, CARD_JOURNAL_INITIAL_LIMIT)));
      const loadKey = cardJournalLoadKey(cardId, normalizedLimit);
      if (!force && state.mobileCardJournalLoadedFor === loadKey) return state.mobileCardJournalPayload;
      state.mobileCardJournalLimit = normalizedLimit;
      state.mobileCardJournalLoading = true;
      renderMobileCardJournal();
      const context = captureMobileCardContext();
      const journalRequest = {};
      state.mobileCardJournalRequest = journalRequest;
      const isCurrent = () => state.mobileCardJournalRequest === journalRequest && context.isCurrent();
      try {
        const data = await api(cardJournalRequestUrl(cardId, normalizedLimit));
        if (!isCurrent()) return null;
        state.mobileCardJournalPayload = data || { entries: [], meta: {} };
        state.mobileCardJournalLoadedFor = loadKey;
        return state.mobileCardJournalPayload;
      } catch (error) {
        if (!isCurrent()) return null;
        if (state.mobileCardJournalLoadedFor === loadKey) state.mobileCardJournalLoadedFor = '';
        state.mobileCardJournalPayload = {
          entries: [{
            action_label: 'Ошибка журнала',
            actor_name: 'СИСТЕМА',
            timestamp: new Date().toISOString(),
            source_label: 'mobile',
            journal_blocks: [{ title: 'Ошибка', text: error.message }],
          }],
          meta: { events_total: 1, events_returned: 1, card_heading: 'Журнал карточки' },
        };
        setStatus(error.message, true);
        return state.mobileCardJournalPayload;
      } finally {
        if (state.mobileCardJournalRequest === journalRequest && context.isCurrent()) {
          state.mobileCardJournalRequest = null;
          state.mobileCardJournalLoading = false;
          renderMobileCardJournal();
        }
      }
    }

    function readMobileCardDraft() {
      const card = currentMobileCard() || {};
      const values = {};
      els.mobileCardDetail?.querySelectorAll('[data-mobile-card-field]').forEach((field) => {
        values[field.getAttribute('data-mobile-card-field')] = field.value;
      });
      // Textareas normalize CRLF and CR. Keep the original when only other fields changed.
      const original = String(card.description ?? '');
      const description = String(values.description ?? original);
      return {
        actor_name: state.actor,
        source: 'ui',
        expected_updated_at: String(card.updated_at || ''),
        vehicle: String(values.vehicle ?? card.vehicle ?? '').trim(),
        title: String(values.title ?? card.title ?? '').trim(),
        description: description === original.replace(/\r\n?/g, '\n') ? original : description,
        column: String(values.column || card.column || state.snapshot?.columns?.[0]?.id || '').trim(),
        tags: readMobileCardTags(),
        vehicle_profile: readMobileCardVehicleProfile(card),
      };
    }

    function mobileCardDraftSnapshot() {
      const fields = els.mobileCardDetail?.querySelectorAll('[data-mobile-card-field], [data-mobile-vehicle-field]') || [];
      return JSON.stringify([Array.from(fields, (field) => field.value), els.mobileCardColumnSelect?.value || '',
        els.mobileCardDeadlineDays?.value || '', els.mobileCardDeadlineHours?.value || '', readMobileCardTags()]);
    }

    function confirmMobileCardDiscard() {
      return !state.mobileCardDraftBaseline || state.mobileCardDraftBaseline === mobileCardDraftSnapshot()
        || window.confirm('Отменить несохранённые изменения карточки?');
    }

    function mobileCardDesktopWorkspaceBlocked() {
      if (!(state.cardSaveInFlight || state.cardFilesMutationRequest || state.cardClientMutationRequest
          || state.cardOpeningShell || state.repairOrderMutationRequest || state.inventoryMaterialSaving
          || els.cardModal?.classList.contains('is-open') || els.repairOrderModal?.classList.contains('is-open'))) return false;
      setStatus('СНАЧАЛА ЗАВЕРШИТЕ РАБОТУ С КАРТОЧКОЙ НА ДРУГОМ ЭКРАНЕ.', true);
      return true;
    }

    function prepareDesktopCardWorkspace() {
      if (state.cardClientCreateSaving) { setStatus('ДОЖДИТЕСЬ СОЗДАНИЯ КЛИЕНТА.', true); return false; }
      if (state.mobileCardSaving || state.mobileCardFilesBusy || state.mobileRepairOrderLoading || state.mobileRepairOrderSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ ИЛИ ОПЕРАЦИИ С ФАЙЛАМИ.', true);
        return false;
      }
      const cardOpen = Boolean(state.mobileCardId || state.mobileCardCreating);
      const orderOpen = Boolean(state.mobileRepairOrderCardId);
      if (cardOpen && !confirmMobileCardDiscard()) return false;
      if (orderOpen && !confirmMobileRepairOrderDiscard()) return false;
      if (cardOpen) closeMobileCardDetail({ discardConfirmed: true });
      if (orderOpen) closeMobileRepairOrderDetail({ discardConfirmed: true });
      return true;
    }

    const MOBILE_CARD_CREATE_PENDING_KEY = 'autostop:mobile-card-create-pending';

    function beginMobileCardCreate(body, guard) {
      const key = JSON.stringify(body);
      if (state.mobileCardCreateAttempt) {
        return state.mobileCardCreateAttempt.key === key ? ''
          : 'ЧЕРНОВИК ИЗМЕНЁН. ДЛЯ СВЕРКИ ВЕРНИТЕ ИСХОДНЫЕ ДАННЫЕ ИЛИ ПРОВЕРЬТЕ ДОСКУ.';
      }
      try {
        if (window.sessionStorage.getItem(MOBILE_CARD_CREATE_PENDING_KEY) !== null) {
          return 'РЕЗУЛЬТАТ СОЗДАНИЯ НЕ ПОДТВЕРЖДЁН. ПРОВЕРЬТЕ ДОСКУ; ПОСЛЕ ПРОВЕРКИ ОТКРОЙТЕ НОВУЮ ВКЛАДКУ ДЛЯ СОЗДАНИЯ.';
        }
        const attempt = guard.cardCreateAttempt(key);
        window.sessionStorage.setItem(MOBILE_CARD_CREATE_PENDING_KEY, '1');
        if (window.sessionStorage.getItem(MOBILE_CARD_CREATE_PENDING_KEY) !== '1') throw new Error('storage');
        // Keep the payload and key only in this editor. Reloads retain just the guard.
        state.mobileCardCreateAttempt = attempt;
        return '';
      } catch (_) {
        return 'НЕВОЗМОЖНО СОХРАНИТЬ ЗАЩИТУ ОТ ПОВТОРА СОЗДАНИЯ КАРТОЧКИ.';
      }
    }

    function finishMobileCardCreate() {
      state.mobileCardCreateAttempt = null;
      try {
        window.sessionStorage.removeItem(MOBILE_CARD_CREATE_PENDING_KEY);
        return window.sessionStorage.getItem(MOBILE_CARD_CREATE_PENDING_KEY) === null;
      } catch (_) {
        return false;
      }
    }

    async function mobileCardWrite(path, body) {
      const controller = new AbortController();
      const timeoutId = window.setTimeout(() => controller.abort(), 45000);
      try {
        return await api(path, { method: 'POST', body, signal: controller.signal });
      } finally {
        window.clearTimeout(timeoutId);
      }
    }

    function cardSaveRevisionCurrent(card, cardId) {
      const version = card?.updated_at;
      // A board refresh or a separate read can finish before an older save reply.
      return Boolean(cardId && card?.id === cardId && typeof version === 'string'
        && version === version.trim() && Number.isFinite(Date.parse(version))
        && !isNewerCardRevision(snapshotCardById(cardId), card)
        && !isNewerCardRevision(state.fullCardCache.get(cardId), card));
    }

    function cardUpdateResponseValid(data, cardId, payload, mode) {
      const card = data?.card, meta = data?.meta, receipt = meta?.verification;
      const previous = payload.expected_updated_at;
      if (!previous || !cardSaveRevisionCurrent(card, cardId) || meta?.response_mode !== mode
          || typeof meta.changed !== 'boolean' || receipt?.card_id !== cardId
          || receipt.updated_at !== card.updated_at || card.title !== payload.title
          || card.column !== payload.column) return false;
      if (meta.changed ? !isNewerCardRevision(card, { updated_at: previous }) : card.updated_at !== previous) return false;
      if (mode === 'full') return card.description === payload.description;
      // Compact replies omit the description. A stale no-op cannot confirm an edited draft.
      return typeof card.vehicle === 'string' && Array.isArray(card.tags)
        && (meta.changed || state.cardInitialPayloadKey === cardModalPayloadKey(payload));
    }

    function mobileCardHasRequiredFields(card) {
      const profile = card?.vehicle_profile;
      const textFields = 'make_display model_display generation_or_platform customer_phone customer_name vin registration_plate pts_series pts_number sts_series sts_number body_number chassis_number engine_code engine_model gearbox_type gearbox_model drivetrain fuel_type steering_system_type brake_front_type brake_rear_type wheel_bolt_pattern oem_notes source_summary data_completion_state raw_input_text raw_image_text image_parse_status display_name'.split(' ');
      const numberFields = 'production_year mileage engine_displacement_l engine_power_hp oil_engine_capacity_l oil_gearbox_capacity_l coolant_capacity_l'.split(' ');
      const listFields = 'customer_phones source_links_or_refs manual_fields autofilled_fields tentative_fields warnings'.split(' ');
      return Boolean(card && typeof card === 'object' && !Array.isArray(card)
        && typeof card.id === 'string' && card.id && card.id === card.id.trim()
        && typeof card.updated_at === 'string' && card.updated_at.trim()
        && ['title', 'vehicle', 'vehicle_raw', 'description', 'column', 'client_id', 'client_vehicle_id', 'created_at', 'deadline_timestamp', 'timer_state'].every((key) => typeof card[key] === 'string')
        && card.title.trim() && card.column.trim()
        && typeof card.archived === 'boolean' && Number.isFinite(card.deadline_total_seconds)
        && Array.isArray(card.attachments) && card.attachments.every((item) => item && typeof item === 'object' && !Array.isArray(item))
        && card.repair_order && typeof card.repair_order === 'object' && !Array.isArray(card.repair_order)
        && typeof card.repair_order.status === 'string'
        && ['works', 'materials', 'payments'].every((key) => Array.isArray(card.repair_order[key]))
        && (Array.isArray(card.tags) || Array.isArray(card.tag_items))
        && profile && typeof profile === 'object' && !Array.isArray(profile)
        && textFields.every((key) => typeof profile[key] === 'string')
        && numberFields.every((key) => profile[key] === null || (typeof profile[key] === 'number' && Number.isFinite(profile[key])))
        && listFields.every((key) => Array.isArray(profile[key]) && profile[key].every((item) => typeof item === 'string'))
        && profile.field_sources && typeof profile.field_sources === 'object' && !Array.isArray(profile.field_sources)
        && Object.values(profile.field_sources).every((value) => typeof value === 'string')
        && typeof profile.source_confidence === 'number' && Number.isFinite(profile.source_confidence)
        && typeof profile.vin_is_suspect === 'boolean' && typeof profile.has_any_data === 'boolean');
    }

    function closeMobileCardDetail({ discardConfirmed = false } = {}) {
      if (state.mobileCardSaving || state.mobileCardFilesBusy) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ ИЛИ ОПЕРАЦИИ С ФАЙЛАМИ.', true);
        return false;
      }
      if (!discardConfirmed && !confirmMobileCardDiscard()) return false;
      invalidateMobileCardContext();
      state.mobileCardId = '';
      state.mobileCardDraftBaseline = '';
      state.mobileCard = null;
      state.mobileCardTab = 'overview';
      state.mobileCardCreating = false;
      state.mobileCardLoading = false;
      state.mobileCardSaving = false;
      state.mobileCardFilesBusy = false;
      resetMobileCardJournal();
      renderMobileShell();
      return true;
    }

    function invalidateMobileCardContext() {
      state.mobileCardContextGeneration = (state.mobileCardContextGeneration || 0) + 1;
      state.mobileCardOpenRequest = null;
      state.mobileCardSaveRequest = null;
      state.mobileCardCreateAttempt = null;
      state.mobileCardFilesRequest = null;
      state.mobileCardJournalRequest = null;
    }

    function captureMobileCardContext() {
      const generation = state.mobileCardContextGeneration || 0;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const cardId = String(state.mobileCardId || '').trim();
      const creating = Boolean(state.mobileCardCreating);
      return {
        actorName: state.actor,
        cardId,
        isCurrent: () => (state.mobileCardContextGeneration || 0) === generation
          && state.viewerStateGeneration === viewerStateGeneration
          && state.operatorSessionToken === operatorSessionToken
          && String(state.mobileCardId || '').trim() === cardId
          && Boolean(state.mobileCardCreating) === creating,
      };
    }

    function openMobileNewCard() {
      openMobileNewCardInColumn('');
    }

    function openMobileNewCardInColumn(columnId) {
      if (state.mobileCardSaving || state.mobileCardFilesBusy || state.mobileRepairOrderLoading || state.mobileRepairOrderSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ ИЛИ ОПЕРАЦИИ С ФАЙЛАМИ.', true);
        return;
      }
      if (mobileCardDesktopWorkspaceBlocked()) return;
      if (!confirmMobileCardDiscard()) return;
      invalidateMobileCardContext();
      state.mobileCardId = '';
      state.mobileCard = emptyMobileCardDraft();
      if (columnId === PARTS_STORE_COLUMN_ID) state.mobileCard.column = PARTS_STORE_COLUMN_ID;
      state.mobileCardTab = 'overview';
      state.mobileCardCreating = true;
      state.mobileCardLoading = false;
      state.mobileCardSaving = false;
      state.mobileCardFilesBusy = false;
      state.activeCard = null;
      state.activeCardIsFull = false;
      state.editingId = '';
      state.pendingCardClientId = '';
      resetMobileCardJournal();
      renderMobileCardDetail();
      state.mobileCardDraftBaseline = mobileCardDraftSnapshot();
      renderMobileShell();
      requestAnimationFrame(() => els.mobileCardTitleInput?.focus({ preventScroll: true }));
      setStatus('НОВАЯ КАРТОЧКА ГОТОВА К ЗАПОЛНЕНИЮ.', false);
    }

    async function openMobileCardDetail(cardId) {
      if (state.mobileCardSaving || state.mobileCardFilesBusy || state.mobileRepairOrderLoading || state.mobileRepairOrderSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ ИЛИ ОПЕРАЦИИ С ФАЙЛАМИ.', true);
        return null;
      }
      if (mobileCardDesktopWorkspaceBlocked()) return null;
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      if (normalizedCardId === state.mobileCardId && !state.mobileCardWriteVerificationPending.has(normalizedCardId)) return state.mobileCard;
      if (!confirmMobileCardDiscard()) return null;
      invalidateMobileCardContext();
      state.mobileCardDraftBaseline = '';
      const snapshotCard = snapshotCardById(normalizedCardId);
      state.mobileCardId = normalizedCardId;
      state.mobileCard = snapshotCard || null;
      state.mobileCardTab = 'overview';
      state.mobileCardCreating = false;
      state.mobileCardLoading = true;
      state.mobileCardSaving = false;
      state.mobileCardFilesBusy = false;
      resetMobileCardJournal();
      renderMobileCardDetail();
      renderMobileShell();
      const context = captureMobileCardContext();
      const openRequest = {};
      state.mobileCardOpenRequest = openRequest;
      const isCurrent = () => state.mobileCardOpenRequest === openRequest && context.isCurrent();
      try {
        const requiresFresh = state.mobileCardWriteVerificationPending.has(normalizedCardId);
        let fullCard;
        if (requiresFresh) {
          const data = await readCardForOpen(normalizedCardId, isCurrent);
          if (!isCurrent()) return null;
          fullCard = data?.card ? applyCardSeenSuppression({
            ...data.card, read_warnings: Array.isArray(data.read_warnings) ? data.read_warnings.slice() : [],
          }) : null;
        } else {
          fullCard = await fetchFullCard(normalizedCardId);
        }
        if (!isCurrent()) return null;
        if (!fullCard) throw new Error('НЕ УДАЛОСЬ ЗАГРУЗИТЬ КАРТОЧКУ.');
        if (requiresFresh && (!mobileCardHasRequiredFields(fullCard) || fullCard.id !== normalizedCardId)) throw new Error('НЕ ПОДТВЕРЖДЕНА ВЕРСИЯ КАРТОЧКИ.');
        if (requiresFresh) cacheFullCard(fullCard);
        state.mobileCardWriteVerificationPending.delete(normalizedCardId);
        state.mobileCardOpenRequest = null;
        state.mobileCard = fullCard;
        state.mobileCardId = state.mobileCard?.id || normalizedCardId;
        state.activeCard = state.mobileCard;
        state.activeCardIsFull = true;
        state.editingId = state.mobileCardId;
        state.pendingCardClientId = state.mobileCard?.client_id || '';
        state.mobileCardLoading = false;
        recordCardOpenSideEffects(state.mobileCardId);
        renderMobileCardDetail();
        state.mobileCardDraftBaseline = mobileCardDraftSnapshot();
        renderMobileShell();
        loadMobileCardJournal({ force: true });
        setStatus('КАРТОЧКА ЗАГРУЖЕНА.', false);
        return state.mobileCard;
      } catch (error) {
        if (!isCurrent()) return null;
        closeMobileCardDetail();
        setStatus(error.message, true);
        return null;
      }
    }

    async function saveMobileCardDetail() {
      const cardId = String(state.mobileCardId || '').trim();
      const isNewCard = state.mobileCardCreating;
      if (state.mobileCardSaving || (!isNewCard && !cardId)) return;
      if (state.mobileCardLoading) return setStatus('ДОЖДИТЕСЬ ЗАГРУЗКИ КАРТОЧКИ.', true);
      if (state.mobileCardFilesBusy) return setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ФАЙЛАМИ.', true);
      if (state.mobileRepairOrderLoading || state.mobileRepairOrderSaving) return setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ.', true);
      if (mobileCardDesktopWorkspaceBlocked()) return;
      if (!isNewCard && state.mobileCardWriteVerificationPending.has(cardId)) return setStatus('РЕЗУЛЬТАТ СОХРАНЕНИЯ НЕ ПОДТВЕРЖДЁН. ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ ЗАНОВО.', true);
      if (!cardVehicleNumbersCanSave(true) || !cardVehicleTextCanSave(true)) return;
      const payload = readMobileCardDraft();
      if (!payload.title) return setStatus(MOBILE_CARD_TITLE_REQUIRED_MESSAGE, true);
      if (!cardTextCanSave(payload, true)) return;
      if (!cardMileageCanSave(payload.vehicle_profile)) return;
      if (!isNewCard && !payload.expected_updated_at) return setStatus('НЕ ПОДТВЕРЖДЕНА ВЕРСИЯ КАРТОЧКИ. ОТКРОЙТЕ ЕЁ ЗАНОВО.', true);
      const context = captureMobileCardContext();
      payload.actor_name = context.actorName;
      const checking = isNewCard && Boolean(state.mobileCardCreateAttempt);
      let guard = null;
      const saveRequest = {};
      state.mobileCardSaveRequest = saveRequest;
      const isCurrent = () => state.mobileCardSaveRequest === saveRequest && context.isCurrent();
      state.mobileCardSaving = true;
      syncMobileCardEditorBusyState();
      if (els.mobileCardSaveButton) {
        els.mobileCardSaveButton.disabled = true;
        els.mobileCardSaveButton.textContent = '...';
      }
      try {
        if (isNewCard) {
          // Lazy function proxies may be asynchronous on the first opening.
          // Load before setting the pending flag or preparing a request.
          guard = await ensureBoardModule('card_save');
          if (!isCurrent()) return null;
          delete payload.expected_updated_at;
          const error = beginMobileCardCreate(payload, guard);
          if (error) return setStatus(error, true);
        } else if (!await requireCardLinkSettled(cardId, isCurrent) || !isCurrent()) return null;
        const data = isNewCard
          ? await guard.requestCardCreation(state.mobileCardCreateAttempt, checking, isCurrent, true)
          : await mobileCardWrite('/api/update_card', { card_id: cardId, ...payload });
        if (!isCurrent()) return null;
        const responseCard = data?.card;
        if (!mobileCardHasRequiredFields(responseCard)
            || (!isNewCard && !cardUpdateResponseValid(data, cardId, payload, 'full'))
            || (isNewCard && !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(responseCard.id))
        ) throw new Error('СЕРВЕР НЕ ПОДТВЕРДИЛ КАРТОЧКУ И ЕЁ ВЕРСИЮ.');
        const markerCleared = !isNewCard || finishMobileCardCreate();
        const updatedCard = cacheFullCard(responseCard);
        state.mobileCardSaveRequest = null;
        state.mobileCardSaving = false;
        state.mobileCard = updatedCard;
        state.mobileCardId = updatedCard?.id || cardId;
        state.mobileCardCreating = false;
        state.activeCard = updatedCard;
        state.activeCardIsFull = true;
        state.editingId = state.mobileCardId;
        state.pendingCardClientId = updatedCard?.client_id || '';
        if (updatedCard) {
          cacheFullCard(updatedCard);
          applySavedCardLocalPatch(updatedCard);
          refreshRepairOrderEntry(updatedCard);
        }
        renderMobileCardDetail();
        state.mobileCardDraftBaseline = mobileCardDraftSnapshot();
        setStatus(!markerCleared ? 'КАРТОЧКА СОЗДАНА. НЕ УДАЛОСЬ СНЯТЬ ЗАЩИТУ ПОВТОРНОГО СОЗДАНИЯ.' : (isNewCard ? 'КАРТОЧКА СОЗДАНА.' : 'КАРТОЧКА СОХРАНЕНА.'), !markerCleared);
        return updatedCard;
      } catch (error) {
        if (isCurrent()) {
          if (isNewCard && !guard) return setStatus('НЕ УДАЛОСЬ ЗАГРУЗИТЬ МОДУЛЬ СОХРАНЕНИЯ. ЗАПРОС НЕ ОТПРАВЛЕН.', true);
          const definite = !checking && !state.mobileCardCreateAttempt?.cardId
            && error?.status === 400 && error?.code === 'validation_error';
          if (isNewCard && definite && !finishMobileCardCreate()) setStatus('СОЗДАНИЕ ОТКЛОНЕНО, НО ЗАЩИТА ПОВТОРА НЕ СНЯТА.', true);
          else if (!definite) {
            if (!isNewCard) state.mobileCardWriteVerificationPending.add(cardId);
            setStatus(isNewCard
              ? 'СОЗДАНИЕ НЕ ПОДТВЕРЖДЕНО. ПОВТОРНОЕ НАЖАТИЕ ТОЛЬКО ПРОВЕРИТ РЕЗУЛЬТАТ. ПРОВЕРЬТЕ ДОСКУ ПЕРЕД ЗАКРЫТИЕМ.'
              : 'РЕЗУЛЬТАТ СОХРАНЕНИЯ НЕ ПОДТВЕРЖДЁН. ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ ЗАНОВО.', true);
          } else setStatus(error.message, true);
        }
        return null;
      } finally {
        if (state.mobileCardSaveRequest === saveRequest && context.isCurrent()) {
          state.mobileCardSaveRequest = null;
          state.mobileCardSaving = false;
          syncMobileCardEditorBusyState();
          if (els.mobileCardSaveButton) {
            els.mobileCardSaveButton.disabled = !isNewCard && state.mobileCardWriteVerificationPending.has(cardId);
            els.mobileCardSaveButton.textContent = state.mobileCardCreateAttempt ? 'ПРОВ.' : 'СОХР.';
          }
        }
      }
    }

    function handleMobileBoardClick(event) {
      const target = event.target;
      const createButton = target instanceof HTMLElement ? target.closest('[data-mobile-create-in]') : null;
      if (createButton && els.mobileBoardColumns?.contains(createButton)) {
        event.preventDefault();
        openMobileNewCardInColumn(createButton.getAttribute('data-mobile-create-in'));
        return;
      }
      const toggleButton = target instanceof HTMLElement ? target.closest('[data-mobile-column-toggle]') : null;
      if (toggleButton && els.mobileBoardColumns?.contains(toggleButton)) {
        event.preventDefault();
        event.stopPropagation();
        toggleMobileColumnExpanded(toggleButton.getAttribute('data-mobile-column-toggle'));
        return;
      }
      const button = target instanceof HTMLElement ? target.closest('[data-mobile-card-id]') : null;
      const cardId = String(button?.getAttribute('data-mobile-card-id') || '').trim();
      if (!cardId || !els.mobileBoardColumns?.contains(button)) return;
      event.preventDefault();
      event.stopPropagation();
      openMobileCardDetail(cardId);
    }

    function handleMobileCardDetailInput(event) {
      const target = event?.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.matches('[data-mobile-card-deadline-field]')) {
        const fieldName = target.getAttribute('data-mobile-card-deadline-field');
        if (fieldName === 'days' || fieldName === 'hours') {
          target.value = String(clampSignalPart(fieldName, finiteNumber(target.value)));
        }
        syncMobileCardDeadlinePreview();
        return;
      }
      if (target.matches('[data-mobile-card-field]')) {
        const draft = readMobileCardDraft();
        if (els.mobileCardTitleLine) els.mobileCardTitleLine.textContent = mobileCardTitle(draft);
      }
    }

    function handleMobileCardDetailClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const journalMoreButton = target.closest('[data-mobile-card-journal-more]');
      if (journalMoreButton && els.mobileCardDetail?.contains(journalMoreButton)) {
        event.preventDefault();
        const nextLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(1, finiteNumber(journalMoreButton.getAttribute('data-mobile-card-journal-more'))));
        if (nextLimit > state.mobileCardJournalLimit) {
          state.mobileCardJournalLoadedFor = '';
          loadMobileCardJournal({ force: true, limit: nextLimit });
        }
        return;
      }
      const removeFileButton = target.closest('[data-mobile-card-remove-file]');
      if (removeFileButton && els.mobileCardDetail?.contains(removeFileButton)) {
        event.preventDefault();
        removeMobileCardFile(removeFileButton.getAttribute('data-mobile-card-remove-file'));
        return;
      }
    }

    function openMobileCardRepairOrder() {
      const cardId = String(state.mobileCardId || '').trim();
      if (!cardId) return;
      openMobileRepairOrderDetail(cardId);
    }

    function mobileColumnIsExpanded(columnId) {
      const normalizedColumnId = String(columnId || '').trim();
      return Boolean(normalizedColumnId && state.mobileExpandedColumns?.has(normalizedColumnId));
    }

    function toggleMobileColumnExpanded(columnId) {
      const normalizedColumnId = String(columnId || '').trim();
      if (!normalizedColumnId) return;
      if (!(state.mobileExpandedColumns instanceof Set)) state.mobileExpandedColumns = new Set();
      if (state.mobileExpandedColumns.has(normalizedColumnId)) {
        state.mobileExpandedColumns.delete(normalizedColumnId);
      } else {
        state.mobileExpandedColumns.add(normalizedColumnId);
      }
      renderMobileBoard();
    }

    function renderMobileBoard() {
      if (!els.mobileBoardColumns) return;
      if (!state.mobileCardCreating && !state.mobileCardId) renderMobileCardDetail();
      if (state.mobileCardCreating || state.mobileCardId) return;
      const snapshot = state.snapshot || {};
      const columns = Array.isArray(snapshot.columns) ? snapshot.columns : [];
      const cards = Array.isArray(snapshot.cards) ? snapshot.cards : [];
      const cardsByColumn = buildBoardCardsByColumn(snapshot);
      if (!columns.length) {
        els.mobileBoardColumns.innerHTML = '<div class="mobile-empty">ДОСКА ЗАГРУЖАЕТСЯ...</div>';
        return;
      }
      const mobileColumns = columns.filter((column) => column.id !== PARTS_STORE_COLUMN_ID);
      if (extraBoardColumnIsOpen()) {
        mobileColumns.push({
            id: '__personal_extra_column__',
            label: 'ДОП. КОЛОНКА · ЛИЧНАЯ',
            is_personal_extra_column: true,
        });
      }
      if (partsStoreColumnIsOpen()) {
        const partsStoreColumn = columns.find((column) => column.id === PARTS_STORE_COLUMN_ID);
        if (partsStoreColumn) mobileColumns.push(partsStoreColumn);
      }
      els.mobileBoardColumns.innerHTML = mobileColumns.map((column) => {
        const columnId = String(column?.id || '').trim();
        const isPersonalExtraColumn = Boolean(column?.is_personal_extra_column);
        const columnCards = isPersonalExtraColumn
          ? extraBoardColumnCards(snapshot)
          : (cardsByColumn.get(columnId) || []);
        const expanded = mobileColumnIsExpanded(columnId);
        const previewCards = expanded ? columnCards : columnCards.slice(0, 4);
        const hiddenCount = Math.max(0, columnCards.length - previewCards.length);
        const toggleHtml = columnCards.length > 4
          ? '<button class="mobile-action mobile-action--ghost mobile-column-card__more" type="button" data-mobile-column-toggle="' + escapeHtml(columnId) + '">' + (expanded ? 'СВЕРНУТЬ' : 'ЕЩЁ ' + hiddenCount) + '</button>'
          : '';
        const cardsHtml = previewCards.length
          ? '<div class="mobile-column-card__cards">' + previewCards.map((card) => {
              const due = String(card?.deadline_label || card?.remaining_label || '').trim();
              return '<button class="mobile-card-mini" type="button" data-mobile-card-id="' + escapeHtml(card?.id || '') + '"><span>' + escapeHtml(mobileCardTitle(card)) + '</span><strong>' + escapeHtml(due) + '</strong></button>';
            }).join('') + '</div>' + toggleHtml
          : '<div class="mobile-card-mini mobile-card-mini--empty"><span>Карточек нет</span></div>';
        const isPartsStoreColumn = columnId === PARTS_STORE_COLUMN_ID;
        const virtualAttribute = isPersonalExtraColumn ? ' data-mobile-virtual-column="extra"' : '';
        return '<section class="mobile-column-card' + (isPartsStoreColumn ? ' mobile-column-card--parts-store' : '') + '" data-mobile-column-id="' + escapeHtml(columnId) + '"' + virtualAttribute + '>'
          + '<div class="mobile-column-card__top">'
            + '<div class="mobile-column-card__title">' + escapeHtml(column?.label || column?.title || 'Колонка') + '</div>'
            + '<div class="mobile-column-card__count">' + escapeHtml(String(columnCards.length)) + '</div>'
          + '</div>'
          + cardsHtml
          + (isPartsStoreColumn ? '<button class="mobile-action mobile-action--ghost" type="button" data-mobile-create-in="parts_store">+ КАРТОЧКА</button>' : '')
        + '</section>';
      }).join('');
    }

    function renderMobileCashboxAction() {
      if (!els.mobileCashboxActionPanel) return;
      const action = String(state.mobileCashboxAction || '');
      const isOpen = ['income', 'expense', 'transfer'].includes(action);
      els.mobileCashboxActionPanel.hidden = !isOpen;
      if (!isOpen) return;
      const titleMap = {
        income: 'ПРИХОД В КАССУ',
        expense: 'СПИСАНИЕ ИЗ КАССЫ',
        transfer: 'ПЕРЕМЕЩЕНИЕ МЕЖДУ КАССАМИ',
      };
      if (els.mobileCashboxActionTitle) els.mobileCashboxActionTitle.textContent = titleMap[action] || 'ОПЕРАЦИЯ';
      const activeId = String(state.activeCashboxId || state.activeCashbox?.cashbox?.id || '').trim();
      const targets = (Array.isArray(state.cashboxes) ? state.cashboxes : []).filter((item) => String(item?.id || '') !== activeId);
      const needsTarget = action === 'transfer';
      if (els.mobileCashboxTargetField) els.mobileCashboxTargetField.hidden = !needsTarget;
      if (els.mobileCashboxTargetSelect) {
        els.mobileCashboxTargetSelect.disabled = !needsTarget || !targets.length;
        els.mobileCashboxTargetSelect.innerHTML = targets.length
          ? targets.map((item) => '<option value="' + escapeHtml(item.id) + '">' + escapeHtml(String(item.name || 'Касса') + ' · ' + cashboxBalanceDisplay(item)) + '</option>').join('')
          : '<option value="">НЕТ ДРУГОЙ КАССЫ</option>';
      }
      if (els.mobileCashboxSubmitButton) {
        els.mobileCashboxSubmitButton.textContent = needsTarget ? 'ПЕРЕМЕСТИТЬ' : 'ПРОВЕСТИ';
      }
      state.cashboxMoneyRequest?.lock();
    }

    function renderMobileCashboxes() {
      if (!els.mobileCashboxList || !els.mobileCashboxDetail) return;
      const items = Array.isArray(state.cashboxes) ? state.cashboxes : [];
      if (!items.length && !state.cashboxesLoaded) {
        els.mobileCashboxList.innerHTML = '<div class="mobile-empty">КАССЫ ЗАГРУЖАЮТСЯ...</div>';
      } else if (!items.length) {
        els.mobileCashboxList.innerHTML = '<div class="mobile-empty">КАСС ПОКА НЕТ.</div>';
      } else {
        els.mobileCashboxList.innerHTML = items.map((item) => {
          const balanceMinor = cashboxBalanceMinor(item);
          const sign = cashboxBalanceSign(balanceMinor);
          const activeClass = item.id === state.activeCashboxId ? ' is-active' : '';
          return '<button class="mobile-cashbox-row' + activeClass + '" type="button" data-mobile-cashbox-id="' + escapeHtml(item.id) + '">'
            + '<div class="mobile-cashbox-row__top">'
              + '<div class="mobile-cashbox-row__name">' + escapeHtml(item.name || 'Касса') + '</div>'
              + '<div class="mobile-cashbox-row__balance" data-balance-sign="' + escapeHtml(sign) + '">' + escapeHtml(cashboxBalanceDisplay(item)) + '</div>'
            + '</div>'
          + '</button>';
        }).join('');
      }
      const activeCashbox = state.activeCashbox?.cashbox
        || items.find((item) => item.id === state.activeCashboxId)
        || items[0]
        || null;
      const hasCashbox = Boolean(activeCashbox?.id);
      if (!hasCashbox) {
        els.mobileCashboxDetail.innerHTML = '<div class="mobile-empty">ВЫБЕРИТЕ ИЛИ СОЗДАЙТЕ КАССУ.</div>';
      } else {
        const stats = state.activeCashbox?.statistics || activeCashbox.statistics || {};
        const balanceMinor = finiteNumber(stats.balance_minor ?? activeCashbox?.statistics?.balance_minor);
        const transactions = visibleCashboxTransactions();
        const transactionHtml = transactions.length
          ? '<div class="mobile-cashbox-transactions">' + transactions.map((item) => {
              const notificationAttributes = cashboxTransactionNotificationAttributes(String(item?.id || '').trim());
              const direction = item?.direction === 'expense' ? 'expense' : 'income';
              const note = String(item?.note || '').trim() || 'Без комментария';
              const amount = cashboxFormatMinorAmount(item?.amount_minor ?? 0).replace(/^-/, '');
              return '<div class="mobile-cashbox-transaction"' + notificationAttributes + '>'
                + '<span>' + escapeHtml(note) + '</span>'
                + '<strong class="mobile-cashbox-transaction__amount" data-direction="' + escapeHtml(direction) + '">' + escapeHtml(direction === 'expense' ? '-' : '+') + escapeHtml(amount) + '</strong>'
              + '</div>';
            }).join('') + '</div>'
          : '<div class="mobile-empty">ДВИЖЕНИЙ ПОКА НЕТ.</div>';
        els.mobileCashboxDetail.innerHTML = '<div class="mobile-cashbox-detail__head">'
            + '<div><div class="mobile-kicker">ВЫБРАНА</div><div class="mobile-cashbox-detail__title">' + escapeHtml(activeCashbox.name || 'Касса') + '</div></div>'
            + '<div class="mobile-cashbox-detail__balance" data-balance-sign="' + escapeHtml(cashboxBalanceSign(balanceMinor)) + '">' + escapeHtml(stats.balance_display || cashboxFormatMinorAmount(balanceMinor)) + '</div>'
          + '</div>'
          + '<div class="mobile-cashbox-detail__stats">'
            + '<div class="mobile-cashbox-stat"><span>Приход</span><strong>' + escapeHtml(stats.income_total_display || cashboxFormatMinorAmount(stats.income_total_minor ?? 0)) + '</strong></div>'
            + '<div class="mobile-cashbox-stat"><span>Списание</span><strong>' + escapeHtml(stats.expense_total_display || cashboxFormatMinorAmount(stats.expense_total_minor ?? 0)) + '</strong></div>'
            + '<div class="mobile-cashbox-stat"><span>Операции</span><strong>' + escapeHtml(String(stats.transactions_total ?? transactions.length ?? 0)) + '</strong></div>'
          + '</div>'
          + transactionHtml
          + (state.activeCashbox?.meta?.has_more || transactions.length < filteredCashboxTransactions().length
            ? '<button class="mobile-action mobile-action--ghost" type="button" data-mobile-cashbox-load-more>ПОКАЗАТЬ ЕЩЁ</button>' : '');
      }
      [els.mobileCashboxIncomeButton, els.mobileCashboxExpenseButton, els.mobileCashboxTransferButton].forEach((button) => {
        if (button) button.disabled = !hasCashbox;
      });
      if (els.mobileCashboxTransferButton) {
        els.mobileCashboxTransferButton.disabled = !hasCashbox || items.length < 2;
      }
      scheduleCashboxNotificationHighlightTimers();
      renderMobileCashboxAction();
      state.cashboxMoneyRequest?.lock();
    }

    function renderMobileRepairOrders() {
      if (!els.mobileRepairOrdersList) return;
      renderMobileRepairOrderDetail();
      if (state.mobileRepairOrderCardId) return;
      if (state.repairOrdersSearchLoading) {
        els.mobileRepairOrdersList.innerHTML = '<div class="mobile-empty">ЗАКАЗ-НАРЯДЫ ЗАГРУЖАЮТСЯ...</div>';
        return;
      }
      if (state.repairOrdersLoadError) {
        els.mobileRepairOrdersList.innerHTML = '<div class="mobile-empty">НЕ УДАЛОСЬ ЗАГРУЗИТЬ ЗАКАЗ-НАРЯДЫ. НАЖМИТЕ «ОБНОВИТЬ».</div>';
        return;
      }
      const items = filterRepairOrdersItems(state.repairOrdersItems);
      if (!items.length && !state.repairOrdersMetaState) {
        els.mobileRepairOrdersList.innerHTML = '<div class="mobile-empty">ЗАКАЗ-НАРЯДЫ ЗАГРУЖАЮТСЯ...</div>';
        return;
      }
      const warning = repairOrdersHiddenWarning();
      const warningHtml = warning ? '<div class="mobile-empty">' + warning + '</div>' : '';
      if (!items.length) {
        els.mobileRepairOrdersList.innerHTML = warningHtml + '<div class="mobile-empty">' + repairOrdersEmptyStateText() + '</div>';
        return;
      }
      const meta = state.repairOrdersMetaState;
      const limitNotice = meta?.has_more ? '<div class="mobile-empty">ЗАГРУЖЕНО ' + meta.returned + ' ИЗ ' + meta.total + ' ЗАКАЗ-НАРЯДОВ.</div>' : '';
      els.mobileRepairOrdersList.innerHTML = warningHtml + limitNotice + items.map((item) => {
        const status = normalizeRepairOrderStatus(item.status || state.repairOrdersFilter);
        const number = String(item.number || '').trim() || '-';
        const vehicle = String(item.vehicle || '').trim() || 'Автомобиль не указан';
        const client = String(item.client || '').trim() || 'Клиент не указан';
        const heading = String(item.summary || item.reason || item.heading || '').trim() || 'Без описания';
        const total = repairOrderListTotalText(item.grand_total, item.works_total);
        return '<button class="mobile-repair-order-row" type="button" data-status="' + escapeHtml(status) + '" data-open-repair-order-card="' + escapeHtml(item.card_id || '') + '">'
          + '<div class="mobile-repair-order-row__top">'
            + '<div class="mobile-repair-order-row__title">ЗН ' + escapeHtml(number) + ' · ' + escapeHtml(vehicle) + '</div>'
            + '<div class="mobile-repair-order-row__sum">' + escapeHtml(total) + '</div>'
          + '</div>'
          + '<div class="mobile-repair-order-row__meta">'
            + '<span>' + escapeHtml(client) + '</span>'
            + '<span>' + escapeHtml(heading) + '</span>'
          + '</div>'
        + '</button>';
      }).join('');
    }

    function mobileRepairOrderSummaryCard(cardId) {
      const normalizedCardId = String(cardId || '').trim();
      const item = (Array.isArray(state.repairOrdersItems) ? state.repairOrdersItems : [])
        .find((entry) => String(entry?.card_id || entry?.id || '') === normalizedCardId) || {};
      const snapshotCard = snapshotCardById(normalizedCardId) || {};
      const repairOrder = normalizeRepairOrder({
        ...(snapshotCard.repair_order || {}),
        number: item.number ?? snapshotCard.repair_order?.number ?? '',
        status: item.status ?? snapshotCard.repair_order?.status ?? state.repairOrdersFilter,
        client: item.client ?? snapshotCard.repair_order?.client ?? '',
        phone: item.phone ?? snapshotCard.repair_order?.phone ?? '',
        vehicle: item.vehicle ?? snapshotCard.repair_order?.vehicle ?? snapshotCard.vehicle ?? '',
        license_plate: item.license_plate ?? snapshotCard.repair_order?.license_plate ?? '',
        vin: item.vin ?? snapshotCard.repair_order?.vin ?? '',
        mileage: item.mileage ?? snapshotCard.repair_order?.mileage ?? '',
        reason: item.reason ?? item.summary ?? item.heading ?? snapshotCard.title ?? '',
        comment: item.comment ?? snapshotCard.repair_order?.comment ?? '',
        works: snapshotCard.repair_order?.works || [],
        materials: snapshotCard.repair_order?.materials || [],
        payments: snapshotCard.repair_order?.payments || [],
      });
      return {
        ...snapshotCard,
        id: normalizedCardId,
        title: snapshotCard.title || item.summary || item.reason || item.heading || repairOrder.reason || 'Заказ-наряд',
        vehicle: snapshotCard.vehicle || repairOrder.vehicle,
        repair_order: repairOrder,
      };
    }

    function currentMobileRepairOrderDraft() {
      const card = state.mobileRepairOrderCard || mobileRepairOrderSummaryCard(state.mobileRepairOrderCardId);
      return repairOrderCardDraft(card, card?.repair_order || {});
    }

    function mobileRepairOrderRowInputHtml(fieldName, label, value, { inputmode = '', placeholder = '' } = {}) {
      return '<label class="mobile-field">'
        + '<span>' + escapeHtml(label) + '</span>'
        + '<input type="text"'
          + (inputmode ? ' inputmode="' + escapeHtml(inputmode) + '"' : '')
          + ' maxlength="220" autocomplete="off"'
          + ' data-mobile-repair-row-field="' + escapeHtml(fieldName) + '"'
          + ' placeholder="' + escapeHtml(placeholder) + '"'
          + ' value="' + escapeHtml(value) + '">'
      + '</label>';
    }

    function mobileRepairOrderLineHtml(section, row, index) {
      const normalized = normalizeRepairOrderRow(row);
      const isMaterials = section === 'materials';
      const totalValue = repairOrderResolvedRowTotalValue(normalized);
      const totalText = repairOrderFormatMoney(totalValue ?? 0);
      const label = (isMaterials ? 'МАТЕРИАЛ ' : 'РАБОТА ') + String(index + 1);
      const materialsFields = isMaterials
        ? '<div class="mobile-repair-order-line__fields mobile-repair-order-line__fields--materials">'
            + mobileRepairOrderRowInputHtml('catalog_number', 'Артикул', normalized.catalog_number, { placeholder: 'Номер' })
            + mobileRepairOrderRowInputHtml('cost_price', 'Закуп', normalized.cost_price, { inputmode: 'decimal', placeholder: '0' })
          + '</div>'
        : '';
      const inventoryHiddenFields = isMaterials
        ? '<input type="hidden" data-mobile-repair-row-field="inventory_item_id" value="' + escapeHtml(normalized.inventory_item_id) + '">'
          + '<input type="hidden" data-mobile-repair-row-field="inventory_movement_id" value="' + escapeHtml(normalized.inventory_movement_id) + '">'
          + '<input type="hidden" data-mobile-repair-row-field="inventory_unit" value="' + escapeHtml(normalized.inventory_unit) + '">'
        : '';
      return '<div class="mobile-repair-order-line" data-mobile-repair-order-row data-mobile-repair-order-row-id="' + escapeHtml(normalized.id) + '" data-mobile-repair-order-section="' + escapeHtml(section) + '" data-mobile-repair-order-index="' + escapeHtml(String(index)) + '">'
        + '<div class="mobile-repair-order-line__top">'
          + '<div class="mobile-repair-order-line__label">' + escapeHtml(label) + '</div>'
          + '<button class="mobile-action mobile-action--ghost mobile-repair-order-remove" type="button" title="Удалить строку" data-mobile-repair-order-remove="' + escapeHtml(section) + '">×</button>'
        + '</div>'
        + inventoryHiddenFields
        + mobileRepairOrderRowInputHtml('name', isMaterials ? 'Наименование' : 'Работа', normalized.name, { placeholder: isMaterials ? 'Материал' : 'Услуга' })
        + materialsFields
        + '<div class="mobile-repair-order-line__fields">'
          + mobileRepairOrderRowInputHtml('quantity', 'Кол-во', normalized.quantity, { inputmode: 'decimal', placeholder: '1' })
          + mobileRepairOrderRowInputHtml('price', 'Цена', normalized.price, { inputmode: 'decimal', placeholder: '0' })
          + mobileRepairOrderRowInputHtml('total', 'Итог', normalized.total, { inputmode: 'decimal', placeholder: 'Авто' })
        + '</div>'
        + '<div class="mobile-repair-order-line__total"><span>Расчет строки</span><strong data-mobile-repair-row-total>' + escapeHtml(totalText) + '</strong></div>'
      + '</div>';
    }

    function renderMobileRepairOrderRows(section, rows) {
      const root = section === 'materials' ? els.mobileRepairOrderMaterials : els.mobileRepairOrderWorks;
      if (!root) return;
      const visibleRows = Array.isArray(rows) && rows.length ? rows : [emptyRepairOrderRow()];
      root.innerHTML = visibleRows.map((row, index) => mobileRepairOrderLineHtml(section, row, index)).join('');
    }

    function readMobileRepairOrderRows(section) {
      const root = section === 'materials' ? els.mobileRepairOrderMaterials : els.mobileRepairOrderWorks;
      if (!root) return [];
      const savedRows = state.mobileRepairOrderCard?.repair_order?.[section] || [];
      return Array.from(root.querySelectorAll('[data-mobile-repair-order-row]')).map((rowElement) => {
        const row = { id: rowElement.dataset.mobileRepairOrderRowId || '' };
        rowElement.querySelectorAll('[data-mobile-repair-row-field]').forEach((field) => {
          row[field.getAttribute('data-mobile-repair-row-field')] = field.value;
        });
        const normalized = normalizeRepairOrderRow(row);
        const saved = row.id && Array.isArray(savedRows) ? savedRows.find((item) => item?.id === row.id) : null;
        if (!saved) return normalized;
        return { ...saved, ...Object.fromEntries(Object.keys(row).map((key) => [key, normalized[key]])) };
      }).filter(repairOrderRowHasAnyData);
    }

    function mobileRepairOrderRowsHaveSafeIds() {
      const canonicalId = (id) => typeof id === 'string' && Boolean(id) && Array.from(id).length <= 80
        && id === id.replace(/[\s\u001c-\u001f\u0085]+/gu, ' ').trim();
      return ['works', 'materials'].every((section) => {
        const saved = state.mobileRepairOrderCard?.repair_order?.[section];
        if (!Array.isArray(saved)) return false;
        if (saved.some((row) => !canonicalId(row?.id))) return false;
        const ids = saved.map((row) => row.id);
        if (ids.some((id) => !id) || new Set(ids).size !== ids.length) return false;
        const root = section === 'materials' ? els.mobileRepairOrderMaterials : els.mobileRepairOrderWorks;
        const displayed = Array.from(root?.querySelectorAll('[data-mobile-repair-order-row]') || [], (row) => row.dataset.mobileRepairOrderRowId || '');
        if (displayed.some((id) => id && !canonicalId(id))) return false;
        const identified = displayed.filter(Boolean);
        return new Set(identified).size === identified.length && identified.every((id) => ids.includes(id));
      });
    }

    function syncMobileRepairOrderLineTotals({ focus = false, section = '', except = null } = {}) {
      let invalid = null;
      [els.mobileRepairOrderWorks, els.mobileRepairOrderMaterials].forEach((root) => {
        if (!root) return;
        root.querySelectorAll('[data-mobile-repair-order-row]').forEach((rowElement) => {
          const tab = rowElement.dataset.mobileRepairOrderSection;
          if (rowElement === except || (section && tab !== section)) return;
          const row = {};
          rowElement.querySelectorAll('[data-mobile-repair-row-field]').forEach((field) => {
            row[field.getAttribute('data-mobile-repair-row-field')] = field.value;
          });
          const total = repairOrderResolvedRowTotalValue(row);
          const totalElement = rowElement.querySelector('[data-mobile-repair-row-total]');
          const field = rowElement.querySelector('[data-mobile-repair-row-field="total"]');
          let message = '';
          if (field?.value.trim()) {
            const entered = parsePaymentAmount(field.value, { rowTotal: true });
            if (!entered) message = 'Проверьте итог строки. Введите рубли и не более двух цифр копеек.';
            else if (total === null || entered.minor !== Math.round(total * 100)) {
              message = 'Итог не совпадает с ценой и количеством. Очистите поле «Итог» для расчёта.';
            }
          }
          if (message && !invalid) invalid = { field, tab, message };
          field?.setAttribute('aria-invalid', message ? 'true' : 'false');
          if (totalElement) totalElement.textContent = message || repairOrderFormatMoney(total ?? 0);
        });
      });
      if (focus && invalid) {
        setMobileRepairOrderTab(invalid.tab);
        invalid.field.focus();
        setStatus(invalid.message, true);
      }
      return !invalid;
    }

    function mobileRepairOrderPaymentCashboxItems() {
      const items = (Array.isArray(state.cashboxes) ? state.cashboxes : [])
        .filter((item) => String(item?.id || '').trim())
        .slice()
        .sort((left, right) => String(left?.name || '').localeCompare(String(right?.name || ''), 'ru'));
      const savedOrder = state.mobileRepairOrderCard?.repair_order;
      const correctionActive = Boolean(savedOrder?.correction_active
        || Object.keys(savedOrder?.active_correction || {}).length);
      return correctionActive
        ? items.filter((item) => Boolean(repairOrderPaymentCashboxBucket(item?.name || '')))
        : items;
    }

    function renderMobileRepairOrderPaymentCashboxes(selectedId = '') {
      if (!els.mobileRepairOrderPaymentCashbox) return;
      const normalizedSelectedId = String(selectedId || els.mobileRepairOrderPaymentCashbox.value || '').trim();
      const items = mobileRepairOrderPaymentCashboxItems();
      const allowedSelectedId = items.some((item) => String(item?.id || '').trim() === normalizedSelectedId)
        ? normalizedSelectedId : '';
      els.mobileRepairOrderPaymentCashbox.innerHTML = items.length
        ? '<option value="">Выберите кассу</option>' + items.map((item) => {
            const itemId = String(item?.id || '').trim();
            const selected = itemId === allowedSelectedId ? ' selected' : '';
            const name = String(item?.name || 'Касса');
            const balance = cashboxBalanceDisplay(item);
            const label = balance ? (name + ' · ' + balance) : name;
            return '<option value="' + escapeHtml(itemId) + '"' + selected + '>' + escapeHtml(label) + '</option>';
          }).join('')
        : '<option value="">Кассы не загружены</option>';
      if (normalizedSelectedId && !allowedSelectedId) els.mobileRepairOrderPaymentCashbox.value = '';
    }

    async function ensureMobileRepairOrderPaymentCashboxes(isCurrent = () => true) {
      if (state.cashboxesLoaded || !els.mobileRepairOrderPaymentCashbox) {
        if (isCurrent()) renderMobileRepairOrderPaymentCashboxes();
        return;
      }
      if (typeof loadCashboxes !== 'function') {
        if (isCurrent()) renderMobileRepairOrderPaymentCashboxes();
        return;
      }
      try {
        await loadCashboxes(false, { deferDetail: true });
      } catch (error) {
        if (isCurrent()) setStatus(error.message, true);
      } finally {
        if (isCurrent()) renderMobileRepairOrderPaymentCashboxes();
      }
    }

    function mobileRepairOrderPaymentCashboxById(cashboxId) {
      const normalizedCashboxId = String(cashboxId || '').trim();
      if (!normalizedCashboxId) return null;
      return mobileRepairOrderPaymentCashboxItems().find((item) => String(item?.id || '').trim() === normalizedCashboxId) || null;
    }

    function mobileRepairOrderPaymentRowHtml(payment) {
      const normalized = normalizeRepairOrderPayment(payment);
      const paymentId = String(normalized.id || ('payment-' + Date.now())).trim();
      const cashboxName = String(normalized.cashbox_name || '').trim() || 'Касса не указана';
      const paidAt = String(normalized.paid_at || '').trim() || 'Дата не указана';
      const note = String(normalized.note || '').trim() || 'Без комментария';
      const method = repairOrderPaymentMethodLabel(normalized.payment_method || 'cash');
      const savedOrder = state.mobileRepairOrderCard?.repair_order;
      const correctionActive = Boolean(savedOrder?.correction_active
        || Object.keys(savedOrder?.active_correction || {}).length);
      const savedPayment = (savedOrder?.payments || []).some((item) => String(item?.id || '').trim() === paymentId);
      const removeDisabled = correctionActive && savedPayment ? ' disabled' : '';
      return '<div class="mobile-repair-order-payment-row" data-mobile-repair-order-payment-row'
          + ' data-mobile-repair-order-payment-id="' + escapeHtml(paymentId) + '"'
          + ' data-mobile-repair-order-payment-amount="' + escapeHtml(normalized.amount) + '"'
          + ' data-mobile-repair-order-payment-paid-at="' + escapeHtml(normalized.paid_at) + '"'
          + ' data-mobile-repair-order-payment-note="' + escapeHtml(normalized.note) + '"'
          + ' data-mobile-repair-order-payment-method="' + escapeHtml(normalized.payment_method) + '"'
          + ' data-mobile-repair-order-payment-actor="' + escapeHtml(normalized.actor_name) + '"'
          + ' data-mobile-repair-order-payment-cashbox-id="' + escapeHtml(normalized.cashbox_id) + '"'
          + ' data-mobile-repair-order-payment-cashbox-name="' + escapeHtml(normalized.cashbox_name) + '"'
          + ' data-mobile-repair-order-payment-cash-transaction-id="' + escapeHtml(normalized.cash_transaction_id) + '">'
        + '<div class="mobile-repair-order-payment-row__body">'
          + '<div class="mobile-repair-order-payment-row__line"><span>' + escapeHtml(note) + '</span><strong>' + escapeHtml(repairOrderFormatMoney(normalized.amount ?? 0)) + '</strong></div>'
          + '<div class="mobile-repair-order-payment-row__meta">' + escapeHtml(method + ' · ' + cashboxName + ' · ' + paidAt) + '</div>'
        + '</div>'
        + '<button class="mobile-action mobile-action--ghost mobile-repair-order-payment-remove" type="button" data-mobile-repair-order-payment-remove="' + escapeHtml(paymentId) + '" title="Удалить оплату"' + removeDisabled + '>×</button>'
      + '</div>';
    }

    function renderMobileRepairOrderPayments(payments) {
      if (!els.mobileRepairOrderPayments) return;
      const normalizedPayments = normalizeRepairOrderPayments(payments || [], '', '');
      els.mobileRepairOrderPayments.innerHTML = normalizedPayments.length
        ? normalizedPayments.map(mobileRepairOrderPaymentRowHtml).join('')
        : '<div class="mobile-empty">ОПЛАТ ПОКА НЕТ.</div>';
      renderMobileRepairOrderPaymentCashboxes();
    }

    function readMobileRepairOrderPayments() {
      if (!els.mobileRepairOrderPayments) return [];
      return Array.from(els.mobileRepairOrderPayments.querySelectorAll('[data-mobile-repair-order-payment-row]')).map((row) => {
        return normalizeRepairOrderPayment({
          id: row.getAttribute('data-mobile-repair-order-payment-id') || '',
          amount: row.getAttribute('data-mobile-repair-order-payment-amount') || '',
          paid_at: row.getAttribute('data-mobile-repair-order-payment-paid-at') || '',
          note: row.getAttribute('data-mobile-repair-order-payment-note') || '',
          payment_method: row.getAttribute('data-mobile-repair-order-payment-method') || 'cash',
          actor_name: row.getAttribute('data-mobile-repair-order-payment-actor') || '',
          cashbox_id: row.getAttribute('data-mobile-repair-order-payment-cashbox-id') || '',
          cashbox_name: row.getAttribute('data-mobile-repair-order-payment-cashbox-name') || '',
          cash_transaction_id: row.getAttribute('data-mobile-repair-order-payment-cash-transaction-id') || '',
        });
      }).filter((item) => item.amount || item.note || item.paid_at);
    }

    function addMobileRepairOrderPayment() {
      const savedOrder = state.mobileRepairOrderCard?.repair_order;
      const correctionActive = Boolean(savedOrder?.correction_active
        || Object.keys(savedOrder?.active_correction || {}).length);
      if (correctionActive) {
        const savedIds = new Set((savedOrder?.payments || []).map((item) => String(item?.id || '').trim()));
        if (readMobileRepairOrderPayments().some((item) => !savedIds.has(item.id))) {
          setStatus('СОХРАНИТЕ ТЕКУЩУЮ ДОПЛАТУ ПЕРЕД СЛЕДУЮЩЕЙ.', true);
          return;
        }
      }
      const amount = String(els.mobileRepairOrderPaymentAmount?.value || '').trim();
      const parsedAmount = parsePaymentAmount(amount);
      if (!parsedAmount) {
        els.mobileRepairOrderPaymentAmount?.focus({ preventScroll: true });
        setStatus('Введите сумму оплаты цифрами, например 1 234,56.', true);
        return;
      }
      const cashboxId = String(els.mobileRepairOrderPaymentCashbox?.value || '').trim();
      const selectedCashbox = mobileRepairOrderPaymentCashboxById(cashboxId);
      if (!cashboxId || !selectedCashbox) {
        els.mobileRepairOrderPaymentCashbox?.focus({ preventScroll: true });
        setStatus('ВЫБЕРИТЕ КАССУ ДЛЯ ОПЛАТЫ.', true);
        return;
      }
      const paymentId = 'mobile-payment-' + Date.now();
      const payment = normalizeRepairOrderPayment({
        id: paymentId,
        amount: parsedAmount.amount,
        paid_at: currentRepairOrderDateTime(),
        note: String(els.mobileRepairOrderPaymentNote?.value || '').trim(),
        payment_method: repairOrderPaymentMethodFromCashboxName(selectedCashbox?.name || '', 'cash'),
        actor_name: state.actor || '',
        cashbox_id: cashboxId,
        cashbox_name: selectedCashbox?.name || '',
      }, paymentId);
      renderMobileRepairOrderPayments(readMobileRepairOrderPayments().concat([payment]));
      if (els.mobileRepairOrderPaymentAmount) els.mobileRepairOrderPaymentAmount.value = '';
      if (els.mobileRepairOrderPaymentNote) els.mobileRepairOrderPaymentNote.value = '';
      renderMobileRepairOrderTotals();
      setStatus('ОПЛАТА ДОБАВЛЕНА В ЧЕРНОВИК ЗН.', false);
    }

    function repairOrderPaymentToRemove(payments, paymentId, transactionId) {
      // Only the cash link distinguishes duplicate IDs. The server needs unique IDs after removal.
      const rows = payments.filter((item) => String(item?.id || '').trim() === paymentId);
      if (rows.length === 1 && !transactionId) return rows[0];
      if (transactionId && rows.length <= 2 && rows.every((row) => row.cash_transaction_id?.trim())) {
        const selected = rows.filter((row) => row.cash_transaction_id === transactionId);
        if (selected.length === 1) return selected[0];
      }
      setStatus('Не удалось однозначно выбрать оплату. Сверьте её с журналом кассы.', true);
      return null;
    }

    function removeMobileRepairOrderPayment(paymentId, transactionId) {
      const normalizedPaymentId = String(paymentId || '').trim();
      if (!normalizedPaymentId) return;
      const savedOrder = state.mobileRepairOrderCard?.repair_order;
      if ((savedOrder?.correction_active || Object.keys(savedOrder?.active_correction || {}).length)
          && (savedOrder?.payments || []).some((item) => String(item?.id || '').trim() === normalizedPaymentId)) {
        setStatus('ПРЕЖНЮЮ ОПЛАТУ НЕЛЬЗЯ УДАЛИТЬ ВО ВРЕМЯ КОРРЕКТИРОВКИ.', true);
        return;
      }
      const payments = readMobileRepairOrderPayments();
      const selected = repairOrderPaymentToRemove(payments, normalizedPaymentId, transactionId);
      if (!selected) return;
      renderMobileRepairOrderPayments(payments.filter((item) => item !== selected));
      renderMobileRepairOrderTotals();
    }

    function renderMobileRepairOrderTotals() {
      if (!els.mobileRepairOrderTotals) return;
      if (!syncMobileRepairOrderLineTotals()) {
        els.mobileRepairOrderTotals.textContent = 'Проверьте итог строки.';
        return;
      }
      const worksTotal = repairOrderRowsTotalValue(readMobileRepairOrderRows('works'));
      const materialsTotal = repairOrderRowsTotalValue(readMobileRepairOrderRows('materials'));
      const subtotal = repairOrderRoundMoney(worksTotal + materialsTotal);
      const payments = readMobileRepairOrderPayments();
      const summary = repairOrderSummaryValue(subtotal, payments);
      els.mobileRepairOrderTotals.innerHTML = ''
        + '<div class="mobile-repair-order-total"><span>Работы</span><strong>' + escapeHtml(repairOrderFormatMoney(worksTotal)) + '</strong></div>'
        + '<div class="mobile-repair-order-total"><span>Материалы</span><strong>' + escapeHtml(repairOrderFormatMoney(materialsTotal)) + '</strong></div>'
        + '<div class="mobile-repair-order-total"><span>Оплачено</span><strong>' + escapeHtml(repairOrderFormatMoney(summary.total_paid)) + '</strong></div>'
        + '<div class="mobile-repair-order-total mobile-repair-order-total--grand"><span>К оплате</span><strong>' + escapeHtml(repairOrderFormatMoney(summary.due_total)) + '</strong></div>';
    }

    function normalizeMobileRepairOrderTab(tab) {
      const normalized = String(tab || '').trim();
      return MOBILE_REPAIR_ORDER_TABS.includes(normalized) ? normalized : 'client';
    }

    function renderMobileRepairOrderTabs() {
      const activeTab = normalizeMobileRepairOrderTab(state.mobileRepairOrderTab);
      state.mobileRepairOrderTab = activeTab;
      els.mobileRepairOrderTabs?.querySelectorAll('[data-mobile-repair-order-tab]').forEach((button) => {
        const selected = button.getAttribute('data-mobile-repair-order-tab') === activeTab;
        button.classList.toggle('is-active', selected);
        button.setAttribute('aria-selected', selected ? 'true' : 'false');
      });
      els.mobileRepairOrderDetail?.querySelectorAll('[data-mobile-repair-order-page]').forEach((page) => {
        page.classList.toggle('is-active', page.getAttribute('data-mobile-repair-order-page') === activeTab);
      });
    }

    function setMobileRepairOrderTab(tab) {
      state.mobileRepairOrderTab = normalizeMobileRepairOrderTab(tab);
      renderMobileRepairOrderTabs();
    }

    function handleMobileRepairOrderTabsClick(event) {
      const button = event.target instanceof HTMLElement ? event.target.closest('[data-mobile-repair-order-tab]') : null;
      if (!button || !els.mobileRepairOrderTabs?.contains(button)) return;
      event.preventDefault();
      setMobileRepairOrderTab(button.getAttribute('data-mobile-repair-order-tab'));
    }

    function clearMobileRepairOrderDetailDom() {
      els.mobileRepairOrderDetail?.querySelectorAll('input, textarea, select').forEach((field) => {
        field.value = field === els.mobileRepairOrderStatusSelect ? 'open' : '';
      });
      for (const key of [
        'mobileRepairOrderWorks', 'mobileRepairOrderMaterials',
        'mobileRepairOrderPayments', 'mobileRepairOrderTotals',
      ]) if (els[key]) els[key].textContent = '';
      if (els.mobileRepairOrderNumber) els.mobileRepairOrderNumber.textContent = 'ЗАКАЗ-НАРЯД';
      if (els.mobileRepairOrderStatus) els.mobileRepairOrderStatus.textContent = 'ОТКРЫТ';
      if (els.mobileRepairOrderSaveButton) els.mobileRepairOrderSaveButton.disabled = true;
      if (els.mobileRepairOrderAddPaymentButton) els.mobileRepairOrderAddPaymentButton.disabled = true;
    }

    function lockMobileRepairOrderEditor() {
      els.mobileRepairOrderDetail?.querySelectorAll(
        'input, textarea, select, [data-mobile-repair-order-add-row], [data-mobile-repair-order-remove], [data-mobile-repair-order-payment-remove], #mobileRepairOrderAddPaymentButton'
      ).forEach((control) => { control.disabled = true; });
    }

    function renderMobileRepairOrderDetail({ preserveDraft = false } = {}) {
      if (!els.mobileRepairOrderDetail) return;
      const detailOpen = Boolean(state.mobileRepairOrderCardId);
      els.mobileRepairOrderDetail.hidden = !detailOpen;
      if (els.mobileRepairOrdersList) els.mobileRepairOrdersList.hidden = detailOpen;
      if (!detailOpen) {
        clearMobileRepairOrderDetailDom();
        return;
      }
      renderMobileRepairOrderTabs();
      const order = currentMobileRepairOrderDraft();
      const loading = Boolean(state.mobileRepairOrderLoading);
      const pending = loading || state.mobileRepairOrderSaving;
      const conflict = state.mobileRepairOrderConflictMessage;
      const warning = conflict || (!pending && repairOrderNeedsVerification(state.mobileRepairOrderCardId)
        ? repairOrderVerificationMessage(state.mobileRepairOrderCardId) : '');
      const busy = pending || Boolean(warning);
      if (els.mobileRepairOrderSaveWarning) {
        els.mobileRepairOrderSaveWarning.textContent = warning;
        els.mobileRepairOrderSaveWarning.classList.toggle('hidden', !warning);
      }
      const closed = normalizeRepairOrderStatus(order.status) === 'closed';
      const correctionActive = Boolean(order.correction_active || Object.keys(order.active_correction || {}).length);
      if (els.mobileRepairOrderNumber) {
        els.mobileRepairOrderNumber.textContent = order.number ? ('ЗН №' + order.number) : 'ЗАКАЗ-НАРЯД';
      }
      if (els.mobileRepairOrderStatus) {
        els.mobileRepairOrderStatus.textContent = repairOrderStatusLabel(order.status);
      }
      if (els.mobileRepairOrderStatusSelect) {
        if (!preserveDraft) els.mobileRepairOrderStatusSelect.value = normalizeRepairOrderStatus(order.status);
        els.mobileRepairOrderStatusSelect.disabled = busy || closed;
      }
      if (!preserveDraft) {
        els.mobileRepairOrderDetail.querySelectorAll('[data-mobile-repair-order-field]').forEach((field) => {
          const fieldName = field.getAttribute('data-mobile-repair-order-field');
          field.value = order[fieldName] || '';
        });
        renderMobileRepairOrderRows('works', order.works);
        renderMobileRepairOrderRows('materials', order.materials);
        renderMobileRepairOrderPayments(order.payments);
      }
      renderMobileRepairOrderTotals();
      els.mobileRepairOrderDetail.querySelectorAll('input, textarea, select').forEach((field) => {
        const copyable = Boolean(conflict) && !closed && !pending && 'readOnly' in field;
        if ('readOnly' in field) field.readOnly = copyable;
        field.disabled = !copyable && (busy || closed);
      });
      els.mobileRepairOrderDetail.querySelectorAll('[data-mobile-repair-order-add-row], [data-mobile-repair-order-remove]').forEach((button) => {
        button.disabled = busy || closed;
      });
      els.mobileRepairOrderDetail.querySelectorAll('[data-mobile-repair-order-payment-remove]').forEach((button) => {
        const paymentId = String(button.getAttribute('data-mobile-repair-order-payment-remove') || '').trim();
        const savedPayment = (state.mobileRepairOrderCard?.repair_order?.payments || [])
          .some((item) => String(item?.id || '').trim() === paymentId);
        button.disabled = busy || closed || (correctionActive && savedPayment);
      });
      if (els.mobileRepairOrderAddPaymentButton) els.mobileRepairOrderAddPaymentButton.disabled = busy || closed;
      if (els.mobileRepairOrderSaveButton) {
        els.mobileRepairOrderSaveButton.disabled = busy;
        els.mobileRepairOrderSaveButton.textContent = pending
          ? '...'
          : (closed ? 'ВЕРНУТЬ' : 'СОХР.');
      }
    }

    function readMobileRepairOrderDraft() {
      const base = currentMobileRepairOrderDraft();
      const values = {};
      els.mobileRepairOrderDetail?.querySelectorAll('[data-mobile-repair-order-field]').forEach((field) => {
        values[field.getAttribute('data-mobile-repair-order-field')] = field.value;
      });
      const payments = readMobileRepairOrderPayments();
      const works = readMobileRepairOrderRows('works');
      const materials = readMobileRepairOrderRows('materials');
      return { ...normalizeRepairOrder({
        ...base,
        ...values,
        client_information: values.comment ?? base.comment,
        payment_method: repairOrderPaymentMethodFromPayments(
          payments,
          values.payment_method || base.payment_method || 'cash'
        ),
        prepayment: repairOrderNumberToRaw(repairOrderPaymentsTotalValue(payments)),
        payments: readMobileRepairOrderPayments(),
        works,
        materials,
      }), works, materials };
    }

    function repairOrderTextWithinLimits(fields, onInvalid = () => {}) {
      for (const [field, label, tab, limit = 160] of fields) {
        if (!field) continue;
        const text = normalizedSingleLineText(field.value);
        if (Array.from(text).length > limit) {
          const message = 'ПОЛЕ «' + label + '»: НЕ БОЛЕЕ ' + limit + ' СИМВОЛОВ.';
          onInvalid(field, tab, message);
          setStatus(message, true);
          return false;
        }
      }
      return true;
    }

    function mobileRepairOrderTextWithinLimits() {
      if (!syncMobileRepairOrderLineTotals({ focus: true })) return false;
      const root = els.mobileRepairOrderDetail;
      return repairOrderTextWithinLimits([
        [root?.querySelector('[data-mobile-repair-order-field="client"]'), 'КЛИЕНТ', 'client'],
        [root?.querySelector('[data-mobile-repair-order-field="vehicle"]'), 'АВТОМОБИЛЬ', 'client'],
        ...Array.from(root?.querySelectorAll('[data-mobile-repair-row-field="catalog_number"]') || [],
          (field) => [field, 'АРТИКУЛ', 'materials']),
        ...Array.from(root?.querySelectorAll('[data-mobile-repair-row-field="name"]') || [],
          (field) => [field, 'НАИМЕНОВАНИЕ', field.closest('[data-mobile-repair-order-row]')?.dataset.mobileRepairOrderSection, 240]),
      ], (field, tab) => {
        setMobileRepairOrderTab(tab);
        field.focus({ preventScroll: true });
      });
    }

    function desktopRepairOrderTextWithinLimits() {
      return repairOrderTextWithinLimits([
        [els.repairOrderClient, 'КЛИЕНТ'],
        [els.repairOrderVehicle, 'АВТОМОБИЛЬ'],
        ...Array.from(els.repairOrderModal?.querySelectorAll('[data-repair-order-cell="catalog_number"]') || [],
          (field) => [field, 'АРТИКУЛ']),
        ...Array.from(els.repairOrderModal?.querySelectorAll('[data-repair-order-cell="name"]') || [],
          (field) => [field, 'НАИМЕНОВАНИЕ', null, 240]),
      ], (field, _tab, message) => {
        if (els.repairOrderPaymentsModal?.classList?.contains('is-open') && els.repairOrderPaymentsMeta) {
          els.repairOrderPaymentsMeta.textContent = message + ' ВЕРНИТЕСЬ К ЗАКАЗ-НАРЯДУ.';
        } else {
          field.focus({ preventScroll: true });
        }
      });
    }

    function mobileRepairOrderDraftSnapshot() {
      const fields = els.mobileRepairOrderDetail?.querySelectorAll('[data-mobile-repair-order-field], [data-mobile-repair-row-field]') || [];
      const rows = els.mobileRepairOrderDetail?.querySelectorAll('[data-mobile-repair-order-row]') || [];
      return JSON.stringify([Array.from(fields, (field) => field.value), Array.from(rows, (row) => [row.dataset.mobileRepairOrderSection, row.dataset.mobileRepairOrderRowId]), readMobileRepairOrderPayments()]);
    }

    function confirmMobileRepairOrderDiscard() {
      if (!state.mobileRepairOrderDraftBaseline) return true;
      const pendingPayment = String(els.mobileRepairOrderPaymentAmount?.value || '').trim()
        || String(els.mobileRepairOrderPaymentNote?.value || '').trim();
      return !pendingPayment && mobileRepairOrderDraftSnapshot() === state.mobileRepairOrderDraftBaseline
        || window.confirm('Отменить несохранённые изменения заказ-наряда?');
    }

    function closeMobileRepairOrderDetail({ discardConfirmed = false } = {}) {
      if (state.mobileRepairOrderSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ.', false);
        return false;
      }
      if (!discardConfirmed && !confirmMobileRepairOrderDiscard()) return false;
      invalidateMobileRepairOrderContext();
      state.mobileRepairOrderCardId = '';
      state.mobileRepairOrderDraftBaseline = '';
      state.mobileRepairOrderCard = null;
      state.mobileRepairOrderTab = 'client';
      state.mobileRepairOrderLoading = false;
      state.mobileRepairOrderSaving = false;
      renderMobileShell();
      return true;
    }

    function invalidateMobileRepairOrderContext() {
      state.mobileRepairOrderContextGeneration = (state.mobileRepairOrderContextGeneration || 0) + 1;
      state.mobileRepairOrderOpenRequest = null;
      state.mobileRepairOrderSaveRequest = null;
      state.mobileRepairOrderConflictMessage = '';
    }

    function captureMobileRepairOrderContext() {
      const generation = state.mobileRepairOrderContextGeneration || 0;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const cardId = String(state.mobileRepairOrderCardId || '').trim();
      return {
        actorName: state.actor,
        cardId,
        isCurrent: () => (state.mobileRepairOrderContextGeneration || 0) === generation
          && state.viewerStateGeneration === viewerStateGeneration
          && state.operatorSessionToken === operatorSessionToken
          && String(state.mobileRepairOrderCardId || '').trim() === cardId,
      };
    }

    function repairOrderReopenQuestion(preview, cardId) {
      const invalid = 'Не удалось проверить сумму сторно. Откройте заказ-наряд заново.';
      if (preview?.card_id !== cardId) throw new Error(invalid);
      const start = 'Заказ будет временно исключён из выручки. ';
      // The API omits payroll_reversals when the operator has no payroll access.
      if (!operatorCanAccessEmployeesCashboxes()) {
        return start + 'Сумма сторно зарплаты скрыта. Уточните её у ответственного. Продолжить?';
      }
      if (!Array.isArray(preview.payroll_reversals)) throw new Error(invalid);
      let total = 0;
      for (const row of preview.payroll_reversals) {
        const minor = row?.amount_minor;
        if (!Number.isSafeInteger(minor) || minor < 0 || !Number.isSafeInteger(total + minor)) {
          throw new Error(invalid);
        }
        total += minor;
      }
      const cents = total % 100;
      const rubles = ((total - cents) / 100).toLocaleString('ru-RU');
      const amount = cents ? rubles + ',' + String(cents).padStart(2, '0') : rubles;
      return start + 'Сторно зарплаты ' + amount + ' ₽. Продолжить?';
    }

    async function requestRepairOrderReopen(context) {
      const { cardId, expectedUpdatedAt, actorName, isCurrent } = context;
      const preview = await api('/api/preview_repair_order_reopen', {
        method: 'POST',
        body: { card_id: cardId, expected_updated_at: expectedUpdatedAt },
      });
      if (!isCurrent() || !window.confirm(repairOrderReopenQuestion(preview, cardId))) return null;
      const reasonCode = String(window.prompt('Код причины: executor_error, work_error, material_error, amount_error или other', 'other') || '').trim();
      const reasonNote = String(window.prompt('Опишите причину исправления', '') || '').trim();
      if (!isCurrent()) return null;
      if (!reasonCode || !reasonNote) {
        setStatus('Нужно указать причину и пояснение.', true);
        return null;
      }
      // Two editors can open the same order. A new status alone cannot identify this correction.
      const key = 'ui-reopen-' + (window.crypto?.randomUUID?.() || Date.now() + '-' + Math.random().toString(16).slice(2));
      const matches = (card) => {
        const order = card?.repair_order;
        const correction = order?.active_correction;
        return card?.updated_at !== expectedUpdatedAt && order?.status === 'open'
          && order.correction_active && typeof correction?.id === 'string' && correction.id.trim()
          && correction.idempotency_key === key;
      };
      try {
        const data = await api('/api/reopen_repair_order', {
          method: 'POST',
          body: {
            card_id: cardId, expected_updated_at: expectedUpdatedAt,
            reason_code: reasonCode, reason_note: reasonNote, idempotency_key: key,
            actor_name: actorName, source: 'ui',
          },
        });
        if (!isCurrent()) return null;
        if (repairOrderUpdateResponseValid(data, cardId, expectedUpdatedAt) && data.meta.changed
            && matches(data.card) && data.meta.correction_id === data.card.repair_order.active_correction.id) {
          return { card: data.card, message: 'Заказ-наряд открыт для исправления.' };
        }
      } catch (error) {
        if (!isCurrent()) return null;
        if (error?.status === 400 && error?.code === 'validation_error') throw error;
      }
      const card = await readRepairOrderAfterAmbiguousWrite(context);
      if (!isCurrent()) return null;
      if (matches(card)) {
        return { card, message: 'Заказ-наряд открыт. Результат подтвержден повторным чтением.' };
      }
      markRepairOrderWriteVerificationPending(cardId);
      setStatus('Ваше исправление не подтверждено. Не повторяйте операцию. Закройте и откройте карточку заново.', true);
      return null;
    }

    function repairOrderStatusMatches(card, status, previousRevision) {
      const order = card.repair_order;
      return card.updated_at !== previousRevision && order.status === status
        && (status === 'closed' ? Boolean(order.closed_at.trim()) && !order.correction_active : !order.closed_at.trim());
    }

    function repairOrderCardFromResponse(data, previousCard, cardId, status) {
      const revision = previousCard.updated_at;
      if (repairOrderUpdateResponseValid(data, cardId, revision) && data.meta.changed
          && data.meta.status === status && repairOrderStatusMatches(data.card, status, revision)) {
        return data.card;
      }
      // Use the same read-only verification as for a lost response, never the pre-write card.
      throw new Error('Получен некорректный ответ о смене статуса.');
    }

    function repairOrderOpenResponseValid(data, cardId) {
      return data?.card_id === cardId && repairOrderCardMatches(data, cardId);
    }

    function repairOrderUpdateResponseValid(data, cardId, previousRevision) {
      return typeof data?.meta?.changed === 'boolean'
        && (data.card_id === undefined || data.card_id === cardId)
        && repairOrderCardMatches(data, cardId)
        && (!data.meta.changed || data.card.updated_at !== previousRevision);
    }

    function repairOrderCardMatches(data, cardId) {
      const strings = (object, fields) => Boolean(object && typeof object === 'object' && !Array.isArray(object)
        && fields.split(' ').every((key) => typeof object[key] === 'string'));
      const complete = (order) => strings(order, 'number date status opened_at closed_at client phone vehicle license_plate vin mileage payment_method tax_label prepayment reason comment note')
        && typeof order.correction_active === 'boolean' && order.active_correction
        && typeof order.active_correction === 'object' && !Array.isArray(order.active_correction)
        && Array.isArray(order.tags) && order.tags.every((tag) => strings(tag, 'label color'))
        && Array.isArray(order.payments) && order.payments.every((payment) => strings(payment, 'id amount paid_at note payment_method actor_name cashbox_id cashbox_name cash_transaction_id'))
        && ['works', 'materials'].every((section) => Array.isArray(order[section]) && order[section].every((row) => strings(row, 'id name catalog_number quantity cost_price price total executor_id executor_name inventory_item_id inventory_movement_id inventory_unit')
          && (!operatorCanAccessEmployeesCashboxes() || strings(row, 'work_executor_id_snapshot work_executor_name_snapshot work_quantity_snapshot work_price_snapshot work_total_snapshot salary_mode_snapshot base_salary_snapshot work_percent_snapshot salary_amount salary_accrued_at work_salary_override_enabled work_salary_guarantee work_salary_percent_override work_salary_cost_price work_salary_note material_executor_id_snapshot material_executor_name_snapshot material_quantity_snapshot material_price_snapshot material_cost_price_snapshot material_percent_snapshot material_profit material_salary_amount material_salary_accrued_at'))));
      return Boolean(mobileCardHasRequiredFields(data?.card) && data.card.id === cardId
        && complete(data.card.repair_order) && complete(data.repair_order)
        && ['open', 'ready', 'closed'].includes(data.card.repair_order.status)
        && data.card.repair_order.status === data.repair_order.status
        && data.card.repair_order.correction_active === data.repair_order.correction_active
        && JSON.stringify(data.card.repair_order.active_correction) === JSON.stringify(data.repair_order.active_correction)
        && JSON.stringify(data.card.repair_order.payments) === JSON.stringify(data.repair_order.payments));
    }

    function applyMobileRepairOrderCard(card, cardId, { persisted = false } = {}) {
      if (!card) return null;
      const resolvedCard = { ...card, id: String(card.id || cardId || '').trim() };
      state.mobileRepairOrderCard = resolvedCard;
      state.mobileRepairOrderCardId = resolvedCard.id;
      state.activeCard = resolvedCard;
      state.editingId = resolvedCard.id;
      state.pendingCardClientId = resolvedCard.client_id || '';
      cacheFullCard(resolvedCard);
      if (persisted) {
        applySavedCardLocalPatch(resolvedCard);
        refreshRepairOrderEntry(resolvedCard);
      }
      return resolvedCard;
    }

    async function readRepairOrderAfterAmbiguousWrite(context, status = '', previousRevision = '') {
      try {
        const data = await api('/api/get_repair_order', {
          method: 'POST',
          body: {
            card_id: context.cardId,
            actor_name: context.actorName,
            source: 'ui',
            create_if_missing: false,
          },
        });
        // Never apply another card or an incomplete response to the active editor.
        if (!context.isCurrent() || !repairOrderOpenResponseValid(data, context.cardId)) return null;
        if (status && data.card.repair_order.status === status
            && !repairOrderStatusMatches(data.card, status, previousRevision)) return null;
        return data.card;
      } catch (_) {
        return null;
      }
    }

    function mobileRepairOrderReadbackMatches(order, patch) {
      if (!order || typeof order !== 'object' || Array.isArray(order) || !patch
          || ['payments', 'works', 'materials'].some((key) => !Array.isArray(patch[key]))) return false;
      if (['payments', 'tags', 'works', 'materials'].some((key) => !Array.isArray(order[key]))) return false;
      const expected = normalizeRepairOrder(patch);
      const actual = normalizeRepairOrder(order);
      const prepayment = repairOrderExactMoney(order.prepayment);
      if (prepayment === null || prepayment !== repairOrderExactMoney(patch.prepayment)
          || String(order.payment_method || '') !== String(patch.payment_method || '')) return false;
      // payment_summary is calculated by the UI and ignored by the server's patch contract.
      const keys = Object.keys(patch).filter((key) => !['payments', 'payment_summary'].includes(key));
      if (!keys.every((key) => Object.prototype.hasOwnProperty.call(expected, key)
          && Object.prototype.hasOwnProperty.call(order, key)
          && JSON.stringify(actual[key]) === JSON.stringify(expected[key]))) return false;
      const editableRowFields = ['name', 'catalog_number', 'quantity', 'cost_price', 'price'];
      if (!['works', 'materials'].every((section) => patch[section].length === order[section].length
          && patch[section].every((row, index) => row && typeof row === 'object' && !Array.isArray(row) && Object.keys(row).every((key) => editableRowFields.includes(key)
            || (typeof row[key] === 'string' && order[section][index]?.[key] === row[key]))))) return false;
      const paymentFields = ['id', 'amount', 'paid_at', 'note', 'payment_method', 'actor_name', 'cashbox_id', 'cashbox_name'];
      return actual.payments.length === expected.payments.length
        && expected.payments.every((payment, index) => {
          const row = actual.payments[index];
          if (!paymentFields.every((key) => row?.[key] === payment[key])) return false;
          if (payment.cash_transaction_id) {
            return row.cash_transaction_id === payment.cash_transaction_id
              && order.payments[index]?.amount === patch.payments[index]?.amount;
          }
          const amount = repairOrderExactMoney(order.payments[index]?.amount);
          return amount !== null && amount === repairOrderExactMoney(patch.payments[index]?.amount);
        });
    }

    async function openMobileRepairOrderDetail(cardId) {
      if (state.mobileRepairOrderSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ.', true);
        return null;
      }
      if (state.mobileCardSaving || state.mobileCardFilesBusy) return setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С КАРТОЧКОЙ.', true);
      if (mobileCardDesktopWorkspaceBlocked()) return null;
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      if (normalizedCardId === state.mobileRepairOrderCardId) {
        if (state.mobileView !== 'repair-orders') setMobileView('repair-orders');
        return state.mobileRepairOrderCard;
      }
      if (!confirmMobileRepairOrderDiscard()) return null;
      if (state.mobileView !== 'repair-orders' && !setMobileView('repair-orders')) return null;
      invalidateMobileRepairOrderContext();
      clearMobileRepairOrderDetailDom();
      state.mobileRepairOrderDraftBaseline = '';
      state.mobileRepairOrderCardId = normalizedCardId;
      state.mobileRepairOrderCard = mobileRepairOrderSummaryCard(normalizedCardId);
      state.mobileRepairOrderTab = 'client';
      state.mobileRepairOrderLoading = true;
      state.mobileRepairOrderSaving = false;
      if (els.mobileRepairOrderPaymentCashbox) els.mobileRepairOrderPaymentCashbox.value = '';
      renderMobileRepairOrderDetail();
      renderMobileShell();
      const context = captureMobileRepairOrderContext();
      const openRequest = {};
      state.mobileRepairOrderOpenRequest = openRequest;
      const isCurrent = () => state.mobileRepairOrderOpenRequest === openRequest && context.isCurrent();
      try {
        const data = await api('/api/get_repair_order', {
          method: 'POST',
          body: {
            card_id: normalizedCardId,
            actor_name: context.actorName,
            source: 'ui',
            create_if_missing: true,
          },
        });
        if (!isCurrent()) return null;
        if (!repairOrderOpenResponseValid(data, normalizedCardId)) throw new Error('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ ЗАКАЗ-НАРЯД И КАРТОЧКУ.');
        const updatedCard = data.card;
        await ensureMobileRepairOrderPaymentCashboxes(isCurrent);
        if (!isCurrent()) return null;
        clearRepairOrderVerificationPending(normalizedCardId);
        applyMobileRepairOrderCard(updatedCard, normalizedCardId);
        state.mobileRepairOrderOpenRequest = null;
        state.mobileRepairOrderLoading = false;
        renderMobileRepairOrderDetail();
        state.mobileRepairOrderDraftBaseline = mobileRepairOrderDraftSnapshot();
        renderMobileShell();
        setStatus('ЗАКАЗ-НАРЯД ЗАГРУЖЕН.', false);
        return updatedCard;
      } catch (error) {
        if (!isCurrent()) return null;
        closeMobileRepairOrderDetail();
        setStatus(error.message, true);
        return null;
      }
    }

    async function saveMobileRepairOrder() {
      const cardId = String(state.mobileRepairOrderCardId || '').trim();
      if (!cardId || state.mobileRepairOrderSaving) return;
      if (state.mobileCardSaving || state.mobileCardFilesBusy) return setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С КАРТОЧКОЙ.', true);
      if (mobileCardDesktopWorkspaceBlocked()) return null;
      if (state.mobileRepairOrderLoading || state.mobileRepairOrderOpenRequest) {
        return setStatus('ДОЖДИТЕСЬ ЗАГРУЗКИ ЗАКАЗ-НАРЯДА.', true);
      }
      if (state.mobileRepairOrderConflictMessage) return setStatus(state.mobileRepairOrderConflictMessage, true);
      if (repairOrderNeedsVerification(cardId)) {
        return setStatus(repairOrderVerificationMessage(cardId), true);
      }
      if (!mobileRepairOrderRowsHaveSafeIds()) {
        return setStatus('НЕ УДАЛОСЬ ПРОВЕРИТЬ СТРОКИ ЗАКАЗ-НАРЯДА. ОБНОВИТЕ ЗАКАЗ-НАРЯД.', true);
      }
      if (!mobileRepairOrderTextWithinLimits()) return null;
      const repairOrder = readMobileRepairOrderDraft();
      const currentOrder = currentMobileRepairOrderDraft();
      const requestedStatus = normalizeRepairOrderStatus(
        els.mobileRepairOrderStatusSelect?.value || repairOrder.status
      );
      const previousPayments = (state.mobileRepairOrderCard?.repair_order?.payments || [])
        .map((item) => ({ ...item }));
      const savedPaymentIds = new Set(previousPayments
        .map((item) => String(item?.id || '').trim()));
      const addedPayments = (repairOrder.payments || [])
        .filter((item) => item?.id && !savedPaymentIds.has(String(item.id).trim()));
      const addedPaymentIds = addedPayments.map((item) => String(item.id).trim());
      const context = captureMobileRepairOrderContext();
      const expectedUpdatedAt = state.mobileRepairOrderCard?.updated_at || '';
      const saveRequest = {};
      let preserveDraft = true;
      let savedDraft = false;
      let updatePending = false;
      let repairOrderPatch = null;
      state.mobileRepairOrderSaveRequest = saveRequest;
      const isCurrent = () => state.mobileRepairOrderSaveRequest === saveRequest && context.isCurrent();
      state.mobileRepairOrderSaving = true;
      lockMobileRepairOrderEditor();
      if (els.mobileRepairOrderSaveButton) {
        els.mobileRepairOrderSaveButton.disabled = true;
        els.mobileRepairOrderSaveButton.textContent = '...';
      }
      try {
        if (normalizeRepairOrderStatus(currentOrder.status) === 'closed') {
          const reopened = await requestRepairOrderReopen({ ...context, expectedUpdatedAt, isCurrent });
          if (!isCurrent() || !reopened) return null;
          const appliedCard = applyMobileRepairOrderCard(reopened.card, cardId, { persisted: true });
          preserveDraft = false;
          savedDraft = true;
          await loadRepairOrders(false);
          if (!isCurrent()) return null;
          setStatus(reopened.message, false);
          return appliedCard;
        }
        repairOrderPatch = { ...repairOrder };
        delete repairOrderPatch.status;
        delete repairOrderPatch.closed_at;
        delete repairOrderPatch.active_correction;
        delete repairOrderPatch.correction_active;
        repairOrderPatch.payments = repairOrderPaymentsForSave(
          repairOrderPatch.payments, state.mobileRepairOrderCard?.repair_order
        );
        updatePending = true;
        const data = await api('/api/update_repair_order', {
          method: 'POST',
          body: {
            card_id: cardId,
            actor_name: context.actorName,
            source: 'ui',
            expected_updated_at: expectedUpdatedAt,
            repair_order: repairOrderPatch,
          },
        });
        if (!isCurrent()) return null;
        if (!repairOrderUpdateResponseValid(data, cardId, expectedUpdatedAt)) {
          throw new Error('Заказ-наряд не подтверждён.');
        }
        let updatedCard = data.card;
        applyMobileRepairOrderCard(updatedCard, cardId, { persisted: true });
        updatePending = false;
        if (addedPaymentIds.length) {
          const responsePayments = data?.card?.repair_order?.payments || data?.repair_order?.payments || [];
          const responseHasNewPayment = Array.isArray(responsePayments)
            && responsePayments.some((item) => addedPaymentIds.includes(String(item?.id || '').trim()));
          const readback = await readRepairOrderAfterAmbiguousWrite({ ...context, isCurrent });
          if (!isCurrent()) return null;
          if (readback) applyMobileRepairOrderCard(readback, cardId, { persisted: true });
          const readbackPayments = readback?.repair_order?.payments || [];
          const prefixUnchanged = repairOrderPaymentPrefixUnchanged(previousPayments, readback?.repair_order?.payments);
          const confirmed = prefixUnchanged
            && addedPayments.every((item) => repairOrderNewPaymentRecorded(readbackPayments, item));
          if (!confirmed) {
            if (!readback || responseHasNewPayment
                || !prefixUnchanged
                || readbackPayments.some((item) => addedPaymentIds.includes(String(item?.id || '').trim()))
                || !updatedCard?.updated_at || readback?.updated_at !== updatedCard.updated_at) {
              markRepairOrderPaymentVerificationPending(cardId);
              setStatus('РЕЗУЛЬТАТ ЗАПИСИ ОПЛАТЫ НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.', true);
            } else {
              setStatus('ОПЛАТА НЕ ЗАПИСАНА В ЗАКАЗ-НАРЯД И КАССУ.', true);
            }
            return null;
          }
          if (!mobileRepairOrderReadbackMatches(readback.repair_order, repairOrderPatch)) {
            markRepairOrderWriteVerificationPending(cardId);
            setStatus('ОПЛАТА СОХРАНЕНА. ОСТАЛЬНЫЕ ИЗМЕНЕНИЯ НЕ ПОДТВЕРЖДЕНЫ; ПРОВЕРЬТЕ И ОТКРОЙТЕ ЗАКАЗ-НАРЯД ЗАНОВО.', true);
            return null;
          }
          updatedCard = readback;
        }
        const previousStatus = normalizeRepairOrderStatus(currentOrder.status);
        let statusWriteError = null;
        let statusReadbackConflict = false;
        if (requestedStatus !== previousStatus) {
          try {
            const statusData = await api('/api/set_repair_order_status', {
              method: 'POST',
              body: {
                card_id: cardId,
                status: requestedStatus,
                expected_updated_at: updatedCard?.updated_at || '',
                ...(requestedStatus === 'closed'
                  ? { idempotency_key: 'mobile-close-' + cardId + '-' + Date.now() }
                  : {}),
                actor_name: context.actorName,
                source: 'ui',
              },
            });
            if (!isCurrent()) return null;
            updatedCard = repairOrderCardFromResponse(statusData, updatedCard, cardId, requestedStatus);
          } catch (error) {
            if (!isCurrent()) return null;
            statusWriteError = error;
            const readback = await readRepairOrderAfterAmbiguousWrite(
              { ...context, isCurrent }, requestedStatus, updatedCard.updated_at
            );
            if (!isCurrent()) return null;
            if (readback) {
              const payments = updatedCard?.repair_order?.payments;
              statusReadbackConflict = !Array.isArray(payments)
                || !repairOrderPaymentPrefixUnchanged(payments, readback.repair_order?.payments)
                || !mobileRepairOrderReadbackMatches(readback.repair_order, repairOrderPatch);
              updatedCard = readback;
            }
            if (!readback || statusReadbackConflict) markRepairOrderWriteVerificationPending(cardId);
          }
        }
        applyMobileRepairOrderCard(updatedCard, cardId, { persisted: true });
        preserveDraft = false;
        await loadRepairOrders(false);
        if (!isCurrent()) return null;
        const statusConfirmed = !repairOrderWriteNeedsVerification(cardId)
          && normalizeRepairOrderStatus(updatedCard?.repair_order?.status) === requestedStatus;
        savedDraft = statusConfirmed;
        if (!savedDraft) preserveDraft = true;
        if (statusReadbackConflict) {
          setStatus('СТАТУС ПРОЧИТАН, НО ДАННЫЕ ЗАКАЗ-НАРЯДА ИЗМЕНИЛИСЬ. ПРОВЕРЬТЕ И ОТКРОЙТЕ ЕГО ЗАНОВО.', true);
        } else if (statusWriteError && repairOrderWriteNeedsVerification(cardId)) {
          setStatus('ПОЛЯ ЗАКАЗ-НАРЯДА СОХРАНЕНЫ, НО РЕЗУЛЬТАТ СМЕНЫ СТАТУСА НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.', true);
        } else if (statusWriteError && !statusConfirmed) {
          setStatus('ПОЛЯ ЗАКАЗ-НАРЯДА СОХРАНЕНЫ, НО СМЕНА СТАТУСА НЕ ПОДТВЕРЖДЕНА: ' + statusWriteError.message, true);
        } else if (statusWriteError) {
          setStatus('ЗАКАЗ-НАРЯД СОХРАНЕН; СТАТУС ПОДТВЕРЖДЕН ПОВТОРНЫМ ЧТЕНИЕМ.', false);
        } else if (addedPaymentIds.length) {
          setStatus('ОПЛАТА СОХРАНЕНА В ЗАКАЗ-НАРЯДЕ И КАССЕ; ПОДТВЕРЖДЕНА ПОВТОРНЫМ ЧТЕНИЕМ.', false);
        } else {
          setStatus('ЗАКАЗ-НАРЯД СОХРАНЕН.', false);
        }
        return updatedCard;
      } catch (error) {
        if (!isCurrent()) return null;
        if (updatePending && !addedPayments.length && !(error?.status === 400 && error?.code === 'validation_error')) {
          if (error?.status === 409 && error?.code === 'card_update_conflict') {
            state.mobileRepairOrderConflictMessage = REPAIR_ORDER_CONFLICT_MESSAGE;
            state.fullCardCache?.delete(cardId);
            setStatus(REPAIR_ORDER_CONFLICT_MESSAGE, true);
          } else {
            markRepairOrderWriteVerificationPending(cardId);
            setStatus(repairOrderVerificationMessage(cardId), true);
          }
          return null;
        }
        if (addedPayments.length) {
          const readback = await readRepairOrderAfterAmbiguousWrite({ ...context, isCurrent });
          if (!isCurrent()) return null;
          const prefixUnchanged = repairOrderPaymentPrefixUnchanged(previousPayments, readback?.repair_order?.payments);
          const confirmed = prefixUnchanged
            && addedPayments.every((item) => repairOrderNewPaymentRecorded(readback?.repair_order?.payments, item));
          if (confirmed) {
            applyMobileRepairOrderCard(readback, cardId, { persisted: true });
            if (!mobileRepairOrderReadbackMatches(readback.repair_order, repairOrderPatch)) {
              markRepairOrderWriteVerificationPending(cardId);
              setStatus('ОПЛАТА СОХРАНЕНА. ОСТАЛЬНЫЕ ИЗМЕНЕНИЯ НЕ ПОДТВЕРЖДЕНЫ; ПРОВЕРЬТЕ И ОТКРОЙТЕ ЗАКАЗ-НАРЯД ЗАНОВО.', true);
              return null;
            }
            preserveDraft = normalizeRepairOrderStatus(readback?.repair_order?.status) !== requestedStatus;
            savedDraft = !preserveDraft;
            setStatus(preserveDraft
              ? 'ОПЛАТА СОХРАНЕНА. СТАТУС НЕ ИЗМЕНЁН; СОХРАНИТЕ ЕГО.'
              : 'ОПЛАТА СОХРАНЕНА В ЗАКАЗ-НАРЯДЕ И КАССЕ; ПОДТВЕРЖДЕНА ПОВТОРНЫМ ЧТЕНИЕМ.', false);
            return readback;
          }
          if (!readback || !prefixUnchanged || (readback.repair_order?.payments || [])
              .some((item) => addedPaymentIds.includes(String(item?.id || '').trim()))
              || !(error?.status === 400 && error?.code === 'validation_error')) {
            markRepairOrderPaymentVerificationPending(cardId);
            setStatus('РЕЗУЛЬТАТ ЗАПИСИ ОПЛАТЫ НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.', true);
            return null;
          }
        }
        setStatus(error.message, true);
        return null;
      } finally {
        if (state.mobileRepairOrderSaveRequest === saveRequest && context.isCurrent()) {
          state.mobileRepairOrderSaveRequest = null;
          state.mobileRepairOrderSaving = false;
          renderMobileRepairOrderDetail({ preserveDraft });
          if (savedDraft) state.mobileRepairOrderDraftBaseline = mobileRepairOrderDraftSnapshot();
        }
      }
    }

    function handleMobileRepairOrdersListClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-open-repair-order-card]');
      if (!(row instanceof HTMLElement)) return;
      event.preventDefault();
      event.stopPropagation();
      openMobileRepairOrderDetail(row.dataset.openRepairOrderCard);
    }

    function handleMobileRepairOrdersListKeydown(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-open-repair-order-card]');
      if (!row) return;
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      openMobileRepairOrderDetail(row.dataset.openRepairOrderCard);
    }

    function handleMobileRepairOrderDetailClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.closest('#mobileRepairOrderAddPaymentButton')) {
        addMobileRepairOrderPayment();
        return;
      }
      const paymentRemoveButton = target.closest('[data-mobile-repair-order-payment-remove]');
      if (paymentRemoveButton instanceof HTMLElement) {
        const row = paymentRemoveButton.closest('[data-mobile-repair-order-payment-row]');
        removeMobileRepairOrderPayment(paymentRemoveButton.getAttribute('data-mobile-repair-order-payment-remove'),
          row?.getAttribute('data-mobile-repair-order-payment-cash-transaction-id'));
        return;
      }
      const addButton = target.closest('[data-mobile-repair-order-add-row]');
      if (addButton instanceof HTMLElement) {
        const section = addButton.getAttribute('data-mobile-repair-order-add-row') === 'materials' ? 'materials' : 'works';
        if (!syncMobileRepairOrderLineTotals({ section, focus: true })) return;
        const rows = readMobileRepairOrderRows(section);
        rows.push(emptyRepairOrderRow());
        renderMobileRepairOrderRows(section, rows);
        renderMobileRepairOrderTotals();
        const root = section === 'materials' ? els.mobileRepairOrderMaterials : els.mobileRepairOrderWorks;
        root?.querySelector('[data-mobile-repair-order-row]:last-child [data-mobile-repair-row-field="name"]')?.focus({ preventScroll: true });
        return;
      }
      const removeButton = target.closest('[data-mobile-repair-order-remove]');
      if (removeButton instanceof HTMLElement) {
        const section = removeButton.getAttribute('data-mobile-repair-order-remove') === 'materials' ? 'materials' : 'works';
        const rowElement = removeButton.closest('[data-mobile-repair-order-row]');
        if (!rowElement || !syncMobileRepairOrderLineTotals({ section, except: rowElement, focus: true })) return;
        rowElement.remove();
        const rows = readMobileRepairOrderRows(section);
        renderMobileRepairOrderRows(section, rows);
        renderMobileRepairOrderTotals();
      }
    }

    function updateRepairOrderRowAmounts(target) {
      if (!(target instanceof HTMLInputElement)) return;
      const field = target.dataset.mobileRepairRowField || target.dataset.repairOrderCell;
      if (field !== 'quantity' && field !== 'price') return;
      const row = target.closest('[data-mobile-repair-order-row], [data-repair-order-row]');
      if (!row) return;
      const quantity = row.querySelector('[data-mobile-repair-row-field="quantity"], [data-repair-order-cell="quantity"]');
      const price = row.querySelector('[data-mobile-repair-row-field="price"], [data-repair-order-cell="price"]');
      const total = row.querySelector('[data-mobile-repair-row-field="total"]');
      const isNew = !row.dataset.mobileRepairOrderRowId && !row.dataset.repairOrderRowId;
      if (!quantity || !price || repairOrderParseNumber(price.value) === null) return;
      if (isNew && field === 'price' && !quantity.value.trim() && !(total?.value ?? row.dataset.repairOrderTotalRaw ?? '').trim()) {
        quantity.value = '1';
      }
      // A saved rounding adjustment belongs to the previous quantity and price.
      if (repairOrderParseNumber(quantity.value) === null) return;
      if (!total) delete row.dataset.repairOrderTotalRaw;
      else if (total.value.trim()) total.value = repairOrderNumberToRaw(repairOrderRowMoney(quantity.value, price.value));
    }

    function handleMobileRepairOrderDetailInput(event) {
      updateRepairOrderRowAmounts(event?.target);
      const target = event?.target;
      if (target === els.mobileRepairOrderStatusSelect && els.mobileRepairOrderStatus) {
        els.mobileRepairOrderStatus.textContent = repairOrderStatusLabel(els.mobileRepairOrderStatusSelect.value);
      }
      renderMobileRepairOrderTotals();
    }

    function mobileClientPhoneLine(client) {
      return compactPhoneLine(client, 'ТЕЛЕФОН НЕ УКАЗАН');
    }

    function mobileClientVehicleTitle(vehicle) {
      return String(vehicle?.vehicle || [vehicle?.brand, vehicle?.model, vehicle?.year].filter(Boolean).join(' ') || 'Автомобиль').trim();
    }

    function mobileClientVehicleMeta(vehicle) {
      return [vehicle?.license_plate, vehicle?.registration_plate, vehicle?.vin].filter(Boolean).join(' · ') || 'VIN / номер не указан';
    }

    function mobileClientOrderMeta(order) {
      return [clientLastVisit(order?.opened_at || order?.date), order?.vehicle].filter(Boolean).join(' · ') || 'ДАННЫЕ О ЗАКАЗ-НАРЯДЕ ОТСУТСТВУЮТ';
    }

    function renderMobileClientsList() {
      if (!els.mobileClientsList) return;
      const clients = Array.isArray(state.clients) ? state.clients : [];
      if (state.mobileClientsLoading) {
        els.mobileClientsList.innerHTML = '<div class="mobile-empty">ЗАГРУЗКА КЛИЕНТОВ...</div>';
        return;
      }
      if (state.clientsLoadError) {
        els.mobileClientsList.innerHTML = '<div class="mobile-empty">НЕ УДАЛОСЬ ЗАГРУЗИТЬ КЛИЕНТОВ. ПОВТОРИТЕ ПОИСК ИЛИ ОТКРОЙТЕ СПИСОК СНОВА.</div>';
        return;
      }
      if (!clients.length) {
        els.mobileClientsList.innerHTML = '<div class="mobile-empty">КЛИЕНТЫ НЕ НАЙДЕНЫ.</div>';
        return;
      }
      els.mobileClientsList.innerHTML = clients.map((client) => {
        const activeClass = client.id === state.clientsActiveId ? ' is-active' : '';
        const displayName = clientDisplayName(client);
        return '<button class="mobile-client-row' + activeClass + '" type="button" data-mobile-client-id="' + escapeHtml(client.id || '') + '">'
          + '<div class="mobile-client-row__top">'
            + '<span class="mobile-client-row__name">' + escapeHtml(displayName) + '</span>'
            + '<span class="mobile-client-row__type">' + escapeHtml(clientTypeDisplayLabel(client.type_label || client.client_type || 'person')) + '</span>'
          + '</div>'
          + '<div class="mobile-client-row__meta">' + escapeHtml(mobileClientPhoneLine(client)) + '</div>'
          + '<div class="mobile-client-row__meta">' + escapeHtml(clientMetaLine(client)) + '</div>'
        + '</button>';
      }).join('');
    }

    function renderMobileClientDetail() {
      if (!els.mobileClientDetail) return;
      if (state.clientsLoadError) {
        els.mobileClientDetail.innerHTML = '<div class="mobile-client-detail__empty">ПРОФИЛЬ СКРЫТ ИЗ-ЗА ОШИБКИ ЗАГРУЗКИ КЛИЕНТОВ.</div>';
        return;
      }
      if (state.mobileClientProfileLoading) {
        els.mobileClientDetail.innerHTML = '<div class="mobile-client-detail__empty">ЗАГРУЗКА ПРОФИЛЯ...</div>';
        return;
      }
      const profile = state.clientsActiveProfile || null;
      const client = profile?.client || null;
      if (!client) {
        const message = state.clientsActiveId ? 'ПРОФИЛЬ НЕ ЗАГРУЖЕН. ВЫБЕРИТЕ КЛИЕНТА ПОВТОРНО.' : 'ВЫБЕРИТЕ КЛИЕНТА, ЧТОБЫ УВИДЕТЬ МАШИНЫ И ЗАКАЗ-НАРЯДЫ.';
        els.mobileClientDetail.innerHTML = '<div class="mobile-client-detail__empty">' + message + '</div>';
        return;
      }
      const vehicles = Array.isArray(profile?.vehicles) ? profile.vehicles : [];
      const orders = Array.isArray(profile?.repair_orders) ? profile.repair_orders : [];
      const warning = clientProfileUnverifiedNote(profile?.meta,
        vehicles.length > 4 || (orders.length > 0 && Math.min(orders.length, 5) < profile.meta.repair_orders_total));
      const vehiclesHtml = vehicles.length
        ? vehicles.slice(0, 4).map((vehicle) => {
          return '<div class="mobile-client-mini">'
            + '<strong>' + escapeHtml(mobileClientVehicleTitle(vehicle)) + '</strong>'
            + '<span>' + escapeHtml(mobileClientVehicleMeta(vehicle)) + '</span>'
          + '</div>';
        }).join('') + clientProfileTruncation(Math.min(vehicles.length, 4), profile.meta.vehicles_total, profile.meta, 'mobile-client-detail__empty')
        : '<div class="mobile-client-detail__empty">МАШИН ПОКА НЕТ.</div>';
      const ordersHtml = orders.length
        ? orders.slice(0, 5).map((order) => {
          const statusKey = normalizeRepairOrderStatus(order?.status);
          const statusLabel = repairOrderStatusLabel(statusKey);
          const cardId = String(order?.card_id || '').trim();
          const tagName = cardId ? 'button' : 'div';
          return '<' + tagName + ' class="mobile-client-mini" type="button" data-mobile-client-order-card="' + escapeHtml(cardId) + '">'
            + '<strong>№ ' + escapeHtml(order?.number || '-') + ' · ' + escapeHtml(statusLabel) + '</strong>'
            + '<span>' + escapeHtml(mobileClientOrderMeta(order)) + '</span>'
            + '<span>' + escapeHtml(clientOrderTotalText(order?.grand_total)) + '</span>'
          + '</' + tagName + '>';
        }).join('') + clientProfileTruncation(Math.min(orders.length, 5), profile.meta.repair_orders_total, profile.meta, 'mobile-client-detail__empty')
        : '<div class="mobile-client-detail__empty">ЗАКАЗ-НАРЯДОВ ПОКА НЕТ.</div>';
      els.mobileClientDetail.innerHTML = '<div class="mobile-client-detail__head">'
          + '<div>'
            + '<div class="mobile-client-detail__name">' + escapeHtml(clientDisplayName(client)) + '</div>'
            + '<div class="mobile-client-detail__meta">' + escapeHtml(mobileClientPhoneLine(client) + warning) + '</div>'
          + '</div>'
          + '<div class="mobile-client-detail__debt">' + escapeHtml(clientDebtAmountText(profile)) + '</div>'
        + '</div>'
        + '<section class="mobile-client-detail__section"><h4>Машины</h4>' + vehiclesHtml + '</section>'
        + '<section class="mobile-client-detail__section"><h4>Заказ-наряды</h4>' + ordersHtml + '</section>';
    }

    function claimMobileMorePanelIntent() {
      const intent = {};
      state.mobileMorePanelIntent = intent;
      return intent;
    }

    function syncMobileMorePanelChrome() {
      const hasPanel = Boolean(String(state.mobileMorePanel || '').trim());
      if (els.mobileMoreGrid) els.mobileMoreGrid.hidden = hasPanel;
      if (els.mobileMoreRefreshButton) els.mobileMoreRefreshButton.hidden = hasPanel;
    }

    function renderMobileClientsPanel(preserveList = false) {
      const isOpen = state.mobileMorePanel === 'clients';
      if (els.mobileClientsPanel) els.mobileClientsPanel.hidden = !isOpen;
      syncMobileMorePanelChrome();
      if (!isOpen) return;
      if (!state.mobileClientsLoading && String(els.mobileClientsSearchInput?.value || '').trim() !== String(state.clientsQuery || '').trim()) {
        if (els.mobileClientsMeta) els.mobileClientsMeta.textContent = 'ПОИСК НЕ ОБНОВЛЁН';
        if (els.mobileClientsList) els.mobileClientsList.innerHTML = '<div class="mobile-empty">ИЗМЕНИТЕ ЗАПРОС ИЛИ ОТКРОЙТЕ СПИСОК СНОВА.</div>';
        if (els.mobileClientDetail) els.mobileClientDetail.innerHTML = '<div class="mobile-client-detail__empty">ПРОФИЛЬ СКРЫТ.</div>';
        return;
      }
      const clients = Array.isArray(state.clients) ? state.clients : [];
      const meta = state.clientsMetaState || {};
      const total = finiteNumber(meta.total, NaN);
      const returned = finiteNumber(meta.returned, NaN);
      if (els.mobileClientsMeta) {
        if (state.mobileClientsLoading) {
          els.mobileClientsMeta.textContent = 'ЗАГРУЗКА...';
        } else if (state.clientsLoaded && !state.clientsMetaState) {
          els.mobileClientsMeta.textContent = 'ОБНОВЛЕНИЕ...';
        } else if (state.clientsLoadError) {
          els.mobileClientsMeta.textContent = 'ОШИБКА ЗАГРУЗКИ';
        } else if (Number.isFinite(total)) {
          els.mobileClientsMeta.textContent = 'ПОКАЗАНО: ' + String(Number.isFinite(returned) ? returned : clients.length) + ' ИЗ ' + String(total);
        } else {
          els.mobileClientsMeta.textContent = clients.length ? ('КЛИЕНТОВ: ' + clients.length) : 'КЛИЕНТОВ ПОКА НЕТ';
        }
      }
      if (!preserveList || !syncClientsListSelection(true)) renderMobileClientsList();
      renderMobileClientDetail();
    }

    async function loadMobileClients({ force = false } = {}) {
      const query = String(els.mobileClientsSearchInput?.value ?? state.clientsQuery ?? '').trim();
      if (!force && state.clientsLoaded && query === String(state.clientsQuery || '').trim()) {
        renderMobileClientsPanel();
        return;
      }
      state.clientsQuery = query;
      if (els.clientsSearchInput) els.clientsSearchInput.value = query;
      state.mobileClientsLoading = true;
      renderMobileClientsPanel();
      const viewerStateGeneration = state.viewerStateGeneration;
      const more = state.mobileMoreRequest;
      const shared = !force && !state.clientsLoaded && !state.clientsLoadError && state.mobileMoreLoading
        && more?.isCurrent?.() && more.clientsSeq === state.clientsRequestSeq
        && more.clientsQuery === query && more.clientsPromise;
      const pending = shared || loadClients({ openModal: false });
      const requestSeq = state.clientsRequestSeq;
      try {
        await pending;
      } finally {
        if (state.mobileClientsLoading && state.viewerStateGeneration === viewerStateGeneration && state.clientsRequestSeq === requestSeq) {
          state.mobileClientsLoading = false;
          renderMobileClientsPanel();
        }
      }
    }

    async function loadMobileClientProfile(clientId) {
      if (state.clientMutationRequest) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ СОХРАНЕНИЯ КЛИЕНТА.', true);
        return;
      }
      const normalizedId = String(clientId || '').trim();
      if (!normalizedId) return;
      state.clientsActiveProfile = null;
      const requestSeq = (state.clientsProfileRequestSeq || 0) + 1;
      state.clientsProfileRequestSeq = requestSeq;
      state.clientsActiveId = normalizedId;
      const request = beginClientProfileSelection(normalizedId, 8, requestSeq);
      const isCurrent = request.isCurrent;
      state.mobileClientProfileLoading = true;
      renderMobileClientsPanel(true);
      try {
        const data = await api('/api/get_client?client_id=' + encodeURIComponent(normalizedId) + '&order_limit=8&include_debt=true');
        if (!isCurrent()) return;
        if (!clientProfileReadValid(data, normalizedId, 8)) throw new Error('ПРОФИЛЬ КЛИЕНТА НЕ ПОДТВЕРЖДЁН.');
        state.clientsActiveProfile = data || null;
      } catch (error) {
        if (isCurrent()) setStatus(error.message, true);
      } finally {
        if (request.owns()) {
          state.mobileClientProfileLoading = false;
          renderMobileClientsPanel(true);
        }
        if (state.clientsProfileSelectionRequest === request) state.clientsProfileSelectionRequest = null;
      }
    }

    function openMobileClientsPanel() {
      claimMobileMorePanelIntent();
      state.mobileMorePanel = 'clients';
      if (els.mobileClientsSearchInput) els.mobileClientsSearchInput.value = String(state.clientsQuery || '');
      renderMobileMore();
      loadMobileClients();
    }

    function closeMobileMorePanel() {
      claimMobileMorePanelIntent();
      if (state.mobileMorePanel === 'clients') {
        if (!state.clientsLoaded || state.clientsMetaState) state.clientsRequestSeq = (state.clientsRequestSeq || 0) + 1;
        if (!state.clientMutationRequest) state.clientsProfileRequestSeq = (state.clientsProfileRequestSeq || 0) + 1;
        state.mobileClientProfileLoading = false;
        state.mobileClientsLoading = false;
        window.clearTimeout(state.mobileClientsSearchTimer);
        state.mobileClientsSearchTimer = null;
      }
      state.mobileMorePanel = '';
      renderMobileMore();
    }

    function handleMobileClientsInput() {
      const query = String(els.mobileClientsSearchInput?.value ?? '').trim();
      window.clearTimeout(state.clientsSearchTimer);
      state.clientsSearchTimer = null;
      state.clientsQuery = query;
      state.clientsLoaded = false;
      state.clientsRequestSeq = (state.clientsRequestSeq || 0) + 1;
      state.clientsMetaState = null;
      if (els.clientsSearchInput) els.clientsSearchInput.value = query;
      state.mobileClientsLoading = true;
      renderMobileClientsPanel();
      window.clearTimeout(state.mobileClientsSearchTimer);
      state.mobileClientsSearchTimer = window.setTimeout(() => loadMobileClients({ force: true }), 180);
    }

    function handleMobileClientsClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const orderButton = target.closest('[data-mobile-client-order-card]');
      if (orderButton && els.mobileClientsPanel?.contains(orderButton)) {
        const cardId = String(orderButton.getAttribute('data-mobile-client-order-card') || '').trim();
        if (!cardId) return;
        event.preventDefault();
        openMobileRepairOrderDetail(cardId);
        return;
      }
      const clientButton = target.closest('[data-mobile-client-id]');
      if (clientButton && els.mobileClientsPanel?.contains(clientButton)) {
        event.preventDefault();
        if (clientProfileSelectionPending(clientButton.getAttribute('data-mobile-client-id'), 8)) return;
        loadMobileClientProfile(clientButton.getAttribute('data-mobile-client-id'));
      }
    }

    // @include employees_mobile.js

    // @include mobile_auxiliary_workspace.js
    function mobileMoreClientsTotal() {
      const metaTotal = finiteNumber(state.clientsMetaState?.total, NaN);
      if (Number.isFinite(metaTotal) && metaTotal >= 0) return metaTotal;
      return Array.isArray(state.clients) ? state.clients.length : 0;
    }

    function mobileMoreModuleRows() {
      const clients = Array.isArray(state.clients) ? state.clients : [];
      const employees = Array.isArray(state.employeeNames) ? state.employeeNames : (state.employees || []);
      const activeEmployees = employees.filter((employee) => Boolean(employee?.is_active)).length;
      const archiveCount = archivedCardsTotal();
      const files = Array.isArray(state.sharedFiles) ? state.sharedFiles : [];
      const storage = state.sharedFilesStorage || {};
      const storageText = storage.limit_bytes
        ? formatBytes(storage.used_bytes ?? 0) + ' / ' + formatBytes(storage.limit_bytes ?? 0)
        : (files.length ? (String(files.length) + ' файл.') : 'Файлов пока нет');
      const loadState = state.mobileMoreLoading
        ? 'ОБНОВЛЯЕТСЯ'
        : (state.mobileMoreLoaded ? 'ДАННЫЕ ГОТОВЫ' : 'ОТКРОЙТЕ ИЛИ ОБНОВИТЕ');
      const rows = [{
        id: 'clients',
        title: 'Клиенты',
        value: String(mobileMoreClientsTotal()),
        status: loadState,
        detail: clients.length
          ? clients.slice(0, 2).map((client) => clientDisplayName(client)).join(' · ')
          : 'База клиентов и машин',
      }];
      if (operatorCanViewEmployees()) {
        rows.push({
          id: 'employees',
          title: 'Сотрудники',
          value: String(finiteNonNegativeNumber(activeEmployees, employees.length)),
          status: loadState,
          detail: employees.length
            ? ('Активных: ' + activeEmployees + ' из ' + employees.length)
            : (operatorHasEmployeesReadOnlyAccess() ? 'Просмотр зарплат и начислений' : 'Зарплата, смены и начисления'),
        });
      }
      rows.push(
        {
          id: 'archive',
          title: 'Архив',
          value: String(archiveCount),
          status: loadState,
          detail: state.archiveLoaded
            ? ('Показано последних: ' + String((state.archiveCards || []).length))
            : 'Закрытые и возвращаемые карточки',
        },
        {
          id: 'files',
          title: 'Файлы',
          value: String(files.length),
          status: loadState,
          detail: storageText,
        },
      );
      return rows;
    }

    function renderMobileMoreModules() {
      if (!els.mobileMoreGrid) return;
      if (els.mobileMoreRefreshButton) {
        els.mobileMoreRefreshButton.disabled = Boolean(state.mobileMoreLoading);
        els.mobileMoreRefreshButton.textContent = state.mobileMoreLoading ? 'ЗАГРУЗКА' : 'ОБНОВИТЬ';
      }
      const rows = mobileMoreModuleRows();
      els.mobileMoreGrid.innerHTML = rows.map((item) => {
        return '<button class="mobile-module-button mobile-module-card" type="button" data-mobile-open="' + escapeHtml(item.id) + '" data-mobile-more-module="' + escapeHtml(item.id) + '">'
          + '<div class="mobile-module-card__top">'
            + '<span class="mobile-module-card__title">' + escapeHtml(item.title) + '</span>'
            + '<span class="mobile-module-card__value" data-mobile-more-value="' + escapeHtml(item.id) + '">' + escapeHtml(item.value) + '</span>'
          + '</div>'
          + '<div class="mobile-module-card__status">' + escapeHtml(item.status) + '</div>'
          + '<div class="mobile-module-card__detail">' + escapeHtml(item.detail) + '</div>'
        + '</button>';
      }).join('');
    }

    async function loadMobileMoreModules({ force = false } = {}) {
      if (state.mobileMoreLoading) return;
      const request = {};
      state.mobileMoreRequest = request;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const isCurrent = () => state.mobileMoreRequest === request
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken;
      state.mobileMoreLoading = true;
      state.mobileMoreError = '';
      renderMobileMoreModules();
      try {
        request.isCurrent = isCurrent;
        request.clientsPromise = loadClients({ openModal: false });
        request.clientsSeq = state.clientsRequestSeq;
        request.clientsQuery = state.clientsQuery;
        const tasks = [
          request.clientsPromise,
          loadArchive(false, { force }),
          loadSharedFiles({ openModal: false }),
        ];
        if (operatorCanViewEmployees()) tasks.push(loadEmployeesReference({ referencesOnly: true }));
        const results = await Promise.allSettled(tasks);
        if (!isCurrent()) return null;
        const failed = results.filter((item) => item.status === 'rejected');
        state.mobileMoreLoaded = true;
        if (failed.length) {
          state.mobileMoreError = 'НЕ ВСЕ МОДУЛИ ОБНОВИЛИСЬ.';
          setStatus(state.mobileMoreError, true);
        }
        return results;
      } finally {
        if (isCurrent()) {
          state.mobileMoreRequest = null;
          state.mobileMoreLoading = false;
          renderMobileMoreModules();
          renderMobileArchivePanel();
          renderMobileSharedFilesPanel();
        }
      }
    }

    function renderMobileMore() {
      renderMobileStatus();
      renderMobileMoreModules();
      renderMobileClientsPanel();
      renderMobileEmployeesPanel();
      renderMobileArchivePanel();
      renderMobileSharedFilesPanel();
      if (!state.mobileMoreLoaded && !state.mobileMoreLoading) {
        loadMobileMoreModules();
      }
    }

    function renderMobileShell({ skipRepairOrderList = false } = {}) {
      if (!els.mobileAppShell || !state.mobileLite) return;
      const view = normalizeMobileView(state.mobileView);
      state.mobileView = view;
      els.mobileAppShell.dataset.mobileActiveView = view;
      document.querySelectorAll('[data-mobile-view]').forEach((button) => {
        if (!els.mobileAppShell.contains(button)) return;
        button.classList.toggle('is-active', button.dataset.mobileView === view);
      });
      document.querySelectorAll('[data-mobile-panel]').forEach((panel) => {
        if (!els.mobileAppShell.contains(panel)) return;
        panel.classList.toggle('is-active', panel.dataset.mobilePanel === view);
      });
      renderMobileStatus();
      if (view === 'board') renderMobileBoard();
      if (view === 'cashboxes') renderMobileCashboxes();
      if (view === 'inventory') renderMobileInventory();
      if (view === 'repair-orders' && !state.mobileRepairOrderCardId && !skipRepairOrderList) renderMobileRepairOrders();
      if (view === 'more') renderMobileMore();
    }

    function clearMobileRepairOrdersSearch() {
      if (state.mobileView !== 'repair-orders' || !(state.repairOrdersQuery || state.repairOrdersRemoteQuery)) return false;
      state.repairOrdersQuery = '';
      state.repairOrdersRemoteQuery = '';
      invalidateRepairOrdersRequests();
      invalidateRepairOrdersListCache();
      return true;
    }

    function setMobileView(view) {
      if (state.cashboxMoneyRequest || state.employeeMoneyMutationOperation || state.employeeSalaryResetPending || state.employeeEditOperation || state.inventorySaving) return false;
      const requested = String(view || '').trim();
      if (requested === 'cashboxes' && !requireEmployeesCashboxesAccess()) return false;
      claimMobileMorePanelIntent();
      const previousView = state.mobileView;
      state.mobileView = normalizeMobileView(view);
      if (previousView === 'cashboxes' && state.mobileView !== 'cashboxes') abortCashboxesLoad();
      clearMobileRepairOrdersSearch();
      renderMobileShell({ skipRepairOrderList: previousView === state.mobileView });
      if (requested === 'more' && state.mobileMorePanel === 'employees') openMobileEmployeesPanel();
      if (state.mobileView === 'cashboxes') {
        loadCashboxes(false, { deferDetail: true, consumeNotifications: true });
      }
      if (state.mobileView === 'inventory') {
        if (!state.inventoryLoaded) loadInventoryItems(false);
        renderInventoryForm();
        loadInventoryMovements();
      }
      if (state.mobileView === 'repair-orders' && !state.repairOrdersMetaState && !state.repairOrdersSearchLoading && typeof loadRepairOrders === 'function') {
        loadRepairOrders(false);
      }
      return true;
    }

    function setMobileCashboxAction(action) {
      if (state.cashboxMoneyRequest) return;
      const normalized = ['income', 'expense', 'transfer'].includes(action) ? action : '';
      if (normalized && !requireEmployeesCashboxesAccess()) return;
      state.mobileCashboxAction = normalized;
      renderMobileCashboxAction();
      if (normalized && els.mobileCashboxAmountInput) els.mobileCashboxAmountInput.focus({ preventScroll: true });
    }

    function handleMobileCashboxListClick(event) {
      const button = event.target instanceof HTMLElement ? event.target.closest('[data-mobile-cashbox-id]') : null;
      const cashboxId = String(button?.getAttribute('data-mobile-cashbox-id') || '').trim();
      if (!cashboxId) return;
      const notification = state.activeCashboxId !== cashboxId ? state.cashboxNotification : null;
      state.activeCashboxId = cashboxId;
      const summaryCashbox = (Array.isArray(state.cashboxes) ? state.cashboxes : []).find((item) => item.id === cashboxId) || null;
      state.activeCashbox = {
        cashbox: summaryCashbox,
        transactions: [],
        meta: summaryCashbox?.statistics || {},
        statistics: summaryCashbox?.statistics || {},
      };
      renderMobileCashboxes();
      loadCashboxDetail(cashboxId, { notification });
    }

    function beginCashboxMoneyRequest() {
      if (state.cashboxMoneyRequest || !state.activeCashbox?.cashbox?.id
        || state.activeCashbox.cashbox.id !== state.activeCashboxId) return null;
      const request = {
        controls: new Map(), inert: new Map(),
        lock() {
          if (state.cashboxMoneyRequest !== request) return;
          const containers = [els.cashboxesModal, els.cashboxTransferModal,
            state.mobileLite ? els.mobileAppShell : els.mobileCashboxActionPanel];
          containers.forEach((container) => {
            for (const control of container?.querySelectorAll?.('button, input, select, textarea') || []) {
              if (!request.controls.has(control)) request.controls.set(control, control.disabled);
              control.disabled = true;
            }
          });
          [els.cashboxesList, els.cashboxTransferTargets, els.mobileCashboxList].forEach((container) => {
            if (!container) return;
            if (!request.inert.has(container)) request.inert.set(container, Boolean(container.inert));
            container.inert = true;
          });
        },
        release() {
          if (state.cashboxMoneyRequest !== request) return;
          state.cashboxMoneyRequest = null;
          request.controls.forEach((disabled, control) => { control.disabled = disabled; });
          request.inert.forEach((inert, container) => { container.inert = inert; });
        },
      };
      state.cashboxMoneyRequest = request;
      abortCashboxesLoad();
      request.lock();
      return request;
    }

    // @include cashbox_money_state.js

    function handleMobileMoreClick(event) {
      const button = event.target instanceof HTMLElement ? event.target.closest('[data-mobile-open]') : null;
      const target = String(button?.getAttribute('data-mobile-open') || '').trim();
      if (target === 'clients') return openMobileClientsPanel();
      if (target === 'employees') return openMobileEmployeesPanel();
      if (target === 'archive') return openMobileArchivePanel();
      if (target === 'files') return openMobileSharedFilesPanel();
      return null;
    }

    function bindMobileShellEvents() {
      if (!els.mobileAppShell || els.mobileAppShell.dataset.bound === 'true') return;
      els.mobileAppShell.dataset.bound = 'true';
      els.mobileAppShell.addEventListener('click', (event) => {
        const viewButton = event.target instanceof HTMLElement ? event.target.closest('[data-mobile-view]') : null;
        if (viewButton && els.mobileAppShell.contains(viewButton)) {
          setMobileView(viewButton.getAttribute('data-mobile-view'));
        }
      });
      els.mobileShellMain?.addEventListener('touchstart', handleMobileShellTouchStart, { passive: true });
      els.mobileShellMain?.addEventListener('touchend', handleMobileShellTouchEnd, { passive: true });
      els.mobileOperatorButton?.addEventListener('click', openOperatorWorkspace);
      els.mobileCardCreateButton?.addEventListener('click', openMobileNewCard);
      els.mobileBoardRefreshButton?.addEventListener('click', () => refreshSnapshot(true));
      els.mobileBoardColumns?.addEventListener('click', handleMobileBoardClick);
      els.mobileCardBackButton?.addEventListener('click', closeMobileCardDetail);
      els.mobileCardSaveButton?.addEventListener('click', () => saveMobileCardDetail());
      els.mobileCardRepairOrderButton?.addEventListener('click', openMobileCardRepairOrder);
      els.mobileCardTabs?.addEventListener('click', handleMobileCardTabsClick);
      els.mobileCardFileAddButton?.addEventListener('click', openMobileCardFilePicker);
      bindFilePicker(els.mobileCardFileInput, () => captureMobileCardContext().isCurrent, uploadMobileCardFiles);
      els.mobileCardJournalRefreshButton?.addEventListener('click', () => loadMobileCardJournal({ force: true }));
      els.mobileCardDetail?.addEventListener('click', handleMobileCardDetailClick);
      els.mobileCardDetail?.addEventListener('input', handleMobileCardDetailInput);
      els.mobileCardDetail?.addEventListener('change', handleMobileCardDetailInput);
      els.mobileCashboxRefreshButton?.addEventListener('click', () => loadCashboxes(false, { deferDetail: true, consumeNotifications: true }));
      els.mobileCashboxList?.addEventListener('click', handleMobileCashboxListClick);
      els.mobileCashboxDetail?.addEventListener('click', (event) => {
        if (event.target.closest?.('[data-mobile-cashbox-load-more]')) void loadMoreCashboxTransactions();
      });
      els.mobileCashboxIncomeButton?.addEventListener('click', () => setMobileCashboxAction('income'));
      els.mobileCashboxExpenseButton?.addEventListener('click', () => setMobileCashboxAction('expense'));
      els.mobileCashboxTransferButton?.addEventListener('click', () => setMobileCashboxAction('transfer'));
      els.mobileCashboxSubmitButton?.addEventListener('click', () => submitMobileCashboxAction());
      els.mobileCashboxActionCancelButton?.addEventListener('click', () => setMobileCashboxAction(''));
      els.mobileInventoryNewButton?.addEventListener('click', resetInventoryForm);
      els.mobileInventoryRefreshButton?.addEventListener('click', () => {
        loadInventoryItems(false, { query: state.inventoryQuery });
        loadInventoryMovements({ force: true });
      });
      els.mobileInventorySearchInput?.addEventListener('input', handleMobileInventorySearchInput);
      els.mobileInventoryItemsList?.addEventListener('click', handleMobileInventoryItemsClick);
      els.mobileInventorySaveButton?.addEventListener('click', saveInventoryItem);
      els.mobileInventoryReplenishButton?.addEventListener('click', replenishInventoryItem);
      els.mobileRepairOrdersRefreshButton?.addEventListener('click', () => {
        if (typeof loadRepairOrders === 'function') loadRepairOrders(false);
      });
      els.mobileRepairOrdersList?.addEventListener('click', handleMobileRepairOrdersListClick);
      els.mobileRepairOrdersList?.addEventListener('keydown', handleMobileRepairOrdersListKeydown);
      els.mobileRepairOrderTabs?.addEventListener('click', handleMobileRepairOrderTabsClick);
      els.mobileRepairOrderBackButton?.addEventListener('click', closeMobileRepairOrderDetail);
      els.mobileRepairOrderSaveButton?.addEventListener('click', () => saveMobileRepairOrder());
      els.mobileRepairOrderDetail?.addEventListener('click', handleMobileRepairOrderDetailClick);
      els.mobileRepairOrderDetail?.addEventListener('input', handleMobileRepairOrderDetailInput);
      els.mobileRepairOrderDetail?.addEventListener('change', handleMobileRepairOrderDetailInput);
      els.mobileMoreRefreshButton?.addEventListener('click', () => loadMobileMoreModules({ force: true }));
      els.mobileMoreGrid?.addEventListener('click', handleMobileMoreClick);
      els.mobileClientsBackButton?.addEventListener('click', closeMobileMorePanel);
      els.mobileClientsSearchInput?.addEventListener('input', handleMobileClientsInput);
      els.mobileClientsPanel?.addEventListener('click', handleMobileClientsClick);
      els.mobileEmployeesBackButton?.addEventListener('click', closeMobileMorePanel);
      els.mobileEmployeesPanel?.addEventListener('click', handleMobileEmployeesClick);
      els.mobileArchiveBackButton?.addEventListener('click', closeMobileMorePanel);
      els.mobileArchiveSearchInput?.addEventListener('input', handleMobileArchiveInput);
      els.mobileArchivePanel?.addEventListener('click', handleMobileArchiveClick);
      els.mobileSharedFilesBackButton?.addEventListener('click', closeMobileMorePanel);
      els.mobileSharedFilesUploadButton?.addEventListener('click', () => els.mobileSharedFilesInput?.click());
      bindFilePicker(els.mobileSharedFilesInput, () => captureViewerRequestContext().isCurrent, uploadMobileSharedFiles);
      els.mobileSharedFilesPanel?.addEventListener('click', handleMobileSharedFilesClick);
    }

    // Offset-free CRM dates already describe the service's wall clock.
    // Only convert actual instants. Never feed display text back into the order form.
    function businessDisplayDateTime(value) {
      if (!value) return '';
      if (typeof value === 'string') {
        const text = value.trim();
        if (REPAIR_ORDER_DOTTED_DATE_PATTERN.test(text)) {
          const display = repairOrderFormDateDisplayValue(text);
          return text.includes(':') ? display : display.split(' ')[0];
        }
        if (/^\d{4}-/.test(text)) {
          if (!repairOrderIsoValid(text)) return '';
          const [date, clock] = text.split(/[Tt ]/);
          if (!clock || !/[Z+-]/.test(clock)) {
            const dotted = date.split('-').reverse().join('.');
            const display = repairOrderFormDateDisplayValue(dotted + ' ' + (clock || '00:00').slice(0, 5));
            return clock ? display : display.split(' ')[0];
          }
          value = date + 'T' + clock.replace(/([+-]\d{2})$/, '$1:00');
        }
      }
      const parsed = value instanceof Date ? value : new Date(value);
      if (Number.isNaN(parsed.getTime())) return '';
      return repairOrderFormDateDisplayValue(currentRepairOrderDateTime(parsed));
    }

    function formatDate(value) {
      if (!value) return 'нет даты';
      const display = businessDisplayDateTime(value);
      return display ? display.replace(' ', ', ') : String(value);
    }

    function boardSearchFieldLabel(field) {
      const labels = {
        short_id: 'ID',
        id: 'ID',
        heading: 'карточка',
        vehicle: 'машина',
        title: 'суть',
        description: 'описание',
        tags: 'метки',
        make_display: 'марка',
        model_display: 'модель',
        vin: 'VIN',
        customer_name: 'клиент',
        customer_phone: 'телефон',
        engine_code: 'двигатель',
        engine_model: 'двигатель',
        gearbox_type: 'КПП',
        gearbox_model: 'КПП',
        drivetrain: 'привод',
        repair_order_number: 'заказ',
        repair_order_client: 'клиент',
        repair_order_phone: 'телефон',
        repair_order_license_plate: 'госномер',
        repair_order_vehicle: 'машина',
        repair_order_vin: 'VIN',
        repair_order_reason: 'причина',
        repair_order_tags: 'метки',
        repair_order_works: 'работы',
        repair_order_materials: 'материалы',
        repair_order_comment: 'комментарий',
        repair_order_note: 'заметка',
      };
      return labels[field] || String(field || '').replace(/^repair_order_/, '').replace(/_/g, ' ');
    }

    function boardSearchCardTitle(card) {
      const vehicle = String(card?.vehicle || '').trim();
      const titleText = String(card?.title || '').trim();
      const heading = String(card?.heading || '').trim();
      if (vehicle && titleText) return vehicle + ' / ' + titleText;
      return vehicle || titleText || heading || 'Карточка без названия';
    }

    function boardSearchCardSummary(card) {
      const summary = boardCardDescription(card).replace(/\s+/g, ' ').trim();
      if (!summary) return 'Описание не указано';
      return summary.length > 180 ? summary.slice(0, 177).trim() + '...' : summary;
    }

    function boardSearchMatchLabel(card) {
      const fields = Array.isArray(card?.match?.fields) ? card.match.fields : [];
      const labels = [];
      fields.forEach((field) => {
        const label = boardSearchFieldLabel(field);
        if (label && !labels.includes(label)) labels.push(label);
      });
      return labels.slice(0, 3).join(' + ') || 'совпадение';
    }

    function boardSearchCacheKey(query) {
      return String(query || '').trim().toLowerCase();
    }

    function abortBoardSearchRequest() {
      if (!state.boardSearch.controller) return;
      state.boardSearch.controller.abort();
      state.boardSearch.controller = null;
    }

    function rememberBoardSearchCache(query) {
      const key = boardSearchCacheKey(query);
      if (!key) return;
      state.boardSearch.completedQuery = key;
      state.boardSearch.completedResults = Array.isArray(state.boardSearch.results)
        ? state.boardSearch.results.slice()
        : [];
      state.boardSearch.completedMeta = state.boardSearch.meta || null;
      state.boardSearch.completedAt = Date.now();
    }

    function reuseBoardSearchCache(query) {
      const key = boardSearchCacheKey(query);
      const ageMs = Date.now() - finiteNumber(state.boardSearch.completedAt);
      if (!key || key !== state.boardSearch.completedQuery || ageMs > BOARD_SEARCH_CACHE_TTL_MS) return false;
      state.boardSearch.results = Array.isArray(state.boardSearch.completedResults)
        ? state.boardSearch.completedResults.slice()
        : [];
      state.boardSearch.meta = state.boardSearch.completedMeta || null;
      state.boardSearch.loading = false;
      state.boardSearch.error = '';
      state.boardSearch.activeIndex = state.boardSearch.results.length ? 0 : -1;
      state.boardSearch.open = true;
      renderBoardSearchResults();
      return true;
    }

    function setBoardSearchOpen(open) {
      state.boardSearch.open = Boolean(open);
      if (els.boardSearchResults) {
        els.boardSearchResults.classList.toggle('is-open', state.boardSearch.open);
      }
      if (els.boardSearchInput) {
        els.boardSearchInput.setAttribute('aria-expanded', state.boardSearch.open ? 'true' : 'false');
      }
    }

    function renderBoardSearchResults() {
      if (!els.boardSearchResults || !els.boardSearchInput) return;
      const query = String(state.boardSearch.query || '').trim();
      const results = Array.isArray(state.boardSearch.results) ? state.boardSearch.results : [];
      if (els.boardSearchClearButton) els.boardSearchClearButton.hidden = !query;
      if (!query || !state.boardSearch.open) {
        els.boardSearchResults.innerHTML = '';
        setBoardSearchOpen(false);
        return;
      }
      const total = finiteNonNegativeNumber(state.boardSearch.meta?.total_matches, results.length);
      const metaText = state.boardSearch.loading
        ? 'ИЩЕМ ПО АКТИВНОЙ ДОСКЕ...'
        : results.length
          ? 'НАЙДЕНО: ' + total + (state.boardSearch.meta?.has_more ? ' · ПОКАЗАНЫ ПЕРВЫЕ ' + results.length : '')
          : 'СОВПАДЕНИЙ НЕТ';
      const helpText = results.length ? 'ENTER ОТКРЫТЬ · ↑/↓ ВЫБОР · ESC ЗАКРЫТЬ' : 'ПОИСК ПО МАШИНЕ, КЛИЕНТУ, VIN, ГОСНОМЕРУ И РАБОТАМ';
      const metaHtml = '<div class="topbar-search__meta"><span>' + escapeHtml(metaText) + '</span><span>' + escapeHtml(helpText) + '</span></div>';
      if (state.boardSearch.error) {
        els.boardSearchResults.innerHTML = metaHtml + '<div class="topbar-search__error">' + escapeHtml(state.boardSearch.error) + '</div>';
        setBoardSearchOpen(true);
        return;
      }
      if (!results.length) {
        const emptyText = state.boardSearch.loading ? 'Поиск выполняется...' : 'В активных карточках ничего не найдено.';
        els.boardSearchResults.innerHTML = metaHtml + '<div class="topbar-search__empty">' + escapeHtml(emptyText) + '</div>';
        setBoardSearchOpen(true);
        return;
      }
      const rowsHtml = results.map((card, index) => {
        const activeClass = index === state.boardSearch.activeIndex ? ' is-active' : '';
        const columnLabel = String(card?.column_label || card?.column || 'ДОСКА').trim().toUpperCase();
        return '<button class="topbar-search__row' + activeClass + '" type="button" role="option" aria-selected="' + (activeClass ? 'true' : 'false') + '" data-board-search-card-id="' + escapeHtml(card?.id || '') + '" data-board-search-index="' + index + '">'
          + '<span class="topbar-search__main">'
            + '<span class="topbar-search__title">' + escapeHtml(boardSearchCardTitle(card)) + '</span>'
            + '<span class="topbar-search__summary">' + escapeHtml(boardSearchCardSummary(card)) + '</span>'
          + '</span>'
          + '<span class="topbar-search__side">'
            + '<span class="topbar-search__column">' + escapeHtml(columnLabel) + '</span>'
            + '<span class="topbar-search__match">' + escapeHtml(boardSearchMatchLabel(card)) + '</span>'
          + '</span>'
        + '</button>';
      }).join('');
      els.boardSearchResults.innerHTML = metaHtml + rowsHtml;
      setBoardSearchOpen(true);
    }

    function clearBoardSearchState({ keepInput = false, keepCache = true } = {}) {
      if (state.boardSearch.timer) window.clearTimeout(state.boardSearch.timer);
      state.boardSearch.timer = null;
      abortBoardSearchRequest();
      state.boardSearch.requestSeq += 1;
      state.boardSearch.query = keepInput ? String(els.boardSearchInput?.value || '').trim() : '';
      state.boardSearch.results = [];
      state.boardSearch.meta = null;
      state.boardSearch.loading = false;
      state.boardSearch.error = '';
      state.boardSearch.activeIndex = -1;
      state.boardSearch.open = false;
      if (!keepCache) {
        state.boardSearch.completedQuery = '';
        state.boardSearch.completedResults = [];
        state.boardSearch.completedMeta = null;
        state.boardSearch.completedAt = 0;
      }
      if (!keepInput && els.boardSearchInput) els.boardSearchInput.value = '';
      renderBoardSearchResults();
    }

    async function loadBoardSearch(query, requestSeq) {
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const isCurrent = () => requestSeq === state.boardSearch.requestSeq
        && viewerStateGeneration === state.viewerStateGeneration
        && operatorSessionToken === state.operatorSessionToken;
      const controller = new AbortController();
      state.boardSearch.controller = controller;
      try {
        const data = await api('/api/search_cards?query=' + encodeURIComponent(query) + '&limit=' + BOARD_SEARCH_LIMIT, { signal: controller.signal });
        if (!isCurrent()) return;
        state.boardSearch.results = Array.isArray(data?.cards) ? data.cards : [];
        state.boardSearch.meta = data?.meta || null;
        state.boardSearch.error = '';
        state.boardSearch.activeIndex = state.boardSearch.results.length ? 0 : -1;
        rememberBoardSearchCache(query);
      } catch (error) {
        if (error.name === 'AbortError') return;
        if (!isCurrent()) return;
        state.boardSearch.results = [];
        state.boardSearch.meta = null;
        state.boardSearch.error = error.message || 'Не удалось выполнить поиск.';
        state.boardSearch.activeIndex = -1;
      } finally {
        if (state.boardSearch.controller === controller) state.boardSearch.controller = null;
        if (isCurrent()) {
          state.boardSearch.loading = false;
          state.boardSearch.open = true;
          renderBoardSearchResults();
        }
      }
    }

    function scheduleBoardSearch() {
      const query = String(els.boardSearchInput?.value || '').trim();
      if (state.boardSearch.timer) window.clearTimeout(state.boardSearch.timer);
      abortBoardSearchRequest();
      state.boardSearch.query = query;
      state.boardSearch.error = '';
      state.boardSearch.meta = null;
      if (query.length < 2) {
        clearBoardSearchState({ keepInput: true });
        return;
      }
      state.boardSearch.requestSeq += 1;
      const requestSeq = state.boardSearch.requestSeq;
      if (reuseBoardSearchCache(query)) return;
      state.boardSearch.results = [];
      state.boardSearch.activeIndex = -1;
      state.boardSearch.loading = true;
      state.boardSearch.open = true;
      renderBoardSearchResults();
      state.boardSearch.timer = window.setTimeout(() => loadBoardSearch(query, requestSeq), BOARD_SEARCH_DEBOUNCE_MS);
    }

    function openBoardSearchOnFocus() {
      const query = String(els.boardSearchInput?.value || '').trim();
      if (!query || query.length < 2) return;
      state.boardSearch.query = query;
      if (reuseBoardSearchCache(query)) return;
      scheduleBoardSearch();
    }

    async function openBoardSearchResult(index) {
      const results = Array.isArray(state.boardSearch.results) ? state.boardSearch.results : [];
      const normalizedIndex = Math.max(0, Math.min(results.length - 1, finiteNonNegativeNumber(index)));
      const cardId = String(results[normalizedIndex]?.id || '').trim();
      if (!cardId) return;
      clearBoardSearchState({ keepInput: true });
      if (els.boardSearchInput) els.boardSearchInput.blur();
      await openCardById(cardId);
    }

    function handleBoardSearchKeydown(event) {
      const results = Array.isArray(state.boardSearch.results) ? state.boardSearch.results : [];
      if (event.key === 'Escape') {
        event.preventDefault();
        if (state.boardSearch.open) setBoardSearchOpen(false);
        else clearBoardSearchState();
        return;
      }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        if (!results.length) return;
        event.preventDefault();
        const direction = event.key === 'ArrowDown' ? 1 : -1;
        const nextIndex = state.boardSearch.activeIndex < 0
          ? 0
          : (state.boardSearch.activeIndex + direction + results.length) % results.length;
        state.boardSearch.activeIndex = nextIndex;
        state.boardSearch.open = true;
        renderBoardSearchResults();
        return;
      }
      if (event.key === 'Enter') {
        if (!results.length) return;
        event.preventDefault();
        openBoardSearchResult(state.boardSearch.activeIndex >= 0 ? state.boardSearch.activeIndex : 0);
      }
    }

    function handleBoardSearchResultsClick(event) {
      const button = event.target.closest('[data-board-search-card-id]');
      if (!button) return;
      const index = finiteNonNegativeNumber(button.dataset.boardSearchIndex);
      openBoardSearchResult(index);
    }

    function handleBoardSearchDocumentClick(event) {
      if (event.target?.closest?.('.topbar-search')) return;
      setBoardSearchOpen(false);
    }

    function boardScaleStorageKey(actor = state.actor) {
      const normalizedActor = String(actor || '').trim().toUpperCase();
      return BOARD_SCALE_STORAGE_KEY_PREFIX + (normalizedActor || 'GUEST');
    }

    function readStoredBoardScale(actor = state.actor) {
      try {
        const rawValue = localStorage.getItem(boardScaleStorageKey(actor));
        if (!rawValue) return null;
        const numeric = Number(rawValue);
        return Number.isFinite(numeric) ? normalizeBoardScale(numeric) : null;
      } catch (_) {
        return null;
      }
    }

    function persistStoredBoardScale(value, actor = state.actor) {
      const scale = normalizeBoardScale(value);
      try {
        localStorage.setItem(boardScaleStorageKey(actor), String(scale));
      } catch (_) {
      }
      return scale;
    }

    function resolveBoardScalePreference(fallbackValue = 1, { persistFallback = false } = {}) {
      const storedScale = readStoredBoardScale();
      if (storedScale !== null) return storedScale;
      const fallbackScale = normalizeBoardScale(fallbackValue);
      if (persistFallback) persistStoredBoardScale(fallbackScale);
      return fallbackScale;
    }

    function applyBoardScalePreference({ fallbackValue = 1, syncInput = false, persistFallback = false } = {}) {
      if (state.mobileLite) return applyBoardScale(1, { syncInput: false });
      return applyBoardScale(resolveBoardScalePreference(fallbackValue, { persistFallback }), { syncInput });
    }

    function normalizeBoardScale(value) {
      const numeric = Number(value);
      if (!Number.isFinite(numeric)) return 1;
      return Math.min(1.5, Math.max(0.5, Math.round(numeric * 100) / 100));
    }

    function finiteNumber(value, fallback = 0) {
      const numeric = Number(value);
      return Number.isFinite(numeric) ? numeric : fallback;
    }

    function finiteNonNegativeNumber(value, fallback = 0) {
      return Math.max(0, finiteNumber(value, fallback));
    }

    function cssPixelNumber(value, fallback = 0) {
      const numeric = parseFloat(String(value || ''));
      return Number.isFinite(numeric) ? numeric : fallback;
    }

    function applyBoardScale(value, { syncInput = false } = {}) {
      const scale = normalizeBoardScale(value);
      state.boardScale = scale;
      els.board.style.setProperty('--board-scale', String(scale));
      adjustBoardBounds();
      const percent = Math.round(scale * 100);
      if (els.boardScaleValue) els.boardScaleValue.textContent = percent + '%';
      if (syncInput && els.boardScaleInput) els.boardScaleInput.value = String(percent);
      return scale;
    }

    function detectMobileLiteMode() {
      try {
        if (window.matchMedia && window.matchMedia(MOBILE_LITE_MEDIA_QUERY).matches) return true;
      } catch (_) {
      }
      const userAgent = String(navigator.userAgent || '');
      if (MOBILE_LITE_USER_AGENT_RE.test(userAgent)) return true;
      return (navigator.maxTouchPoints || 0) > 0 && window.innerWidth <= MOBILE_LITE_BREAKPOINT;
    }

    function applyMobileLiteMode(nextMode = detectMobileLiteMode()) {
      const enabled = Boolean(nextMode);
      const changed = enabled !== state.mobileLite;
      state.mobileLite = enabled;
      document.body.classList.toggle('is-mobile-lite', enabled);
      if (!changed) return enabled;
      if (enabled) {
        state.boardPan.active = false;
        state.boardPan.pointerId = null;
        state.boardPan.moved = false;
        state.boardViewportPrimed = false;
        if (els.boardScroll) els.boardScroll.classList.remove('is-panning');
        if (els.board) applyBoardScale(1, { syncInput: false });
      } else if (els.board) {
        applyBoardScalePreference({ fallbackValue: state.snapshot?.settings?.board_scale ?? 1, syncInput: true, persistFallback: false });
        renderBoard();
      }
      if (!enabled && els.clientsModal?.classList.contains('is-open')) syncDesktopClientProfile();
      const refreshMobileOrders = enabled && clearMobileRepairOrdersSearch();
      renderMobileShell();
      if (refreshMobileOrders && typeof loadRepairOrders === 'function') loadRepairOrders(false);
      return enabled;
    }

    function syncMobileLiteMode() {
      return applyMobileLiteMode(detectMobileLiteMode());
    }

    function clampBoardScroll(left = els.boardScroll.scrollLeft, top = els.boardScroll.scrollTop) {
      const maxLeft = Math.max(0, els.boardScroll.scrollWidth - els.boardScroll.clientWidth);
      const maxTop = Math.max(0, els.boardScroll.scrollHeight - els.boardScroll.clientHeight);
      const rawLeft = finiteNumber(left, NaN);
      const rawTop = finiteNumber(top, NaN);
      const safeLeft = Number.isFinite(rawLeft) ? rawLeft : els.boardScroll.scrollLeft;
      const safeTop = Number.isFinite(rawTop) ? rawTop : els.boardScroll.scrollTop;
      const nextLeft = Math.min(maxLeft, Math.max(0, safeLeft));
      const nextTop = Math.min(maxTop, Math.max(0, safeTop));
      els.boardScroll.scrollLeft = nextLeft;
      els.boardScroll.scrollTop = nextTop;
      return { left: nextLeft, top: nextTop, maxLeft, maxTop };
    }

    function boardViewportAnchor() {
      return {
        x: els.boardScroll.clientWidth / 2,
        y: els.boardScroll.clientHeight / 2,
      };
    }

    function boardCanvasLayout() {
      if (state.mobileLite) {
        return {
          left: 0,
          top: 0,
          right: 0,
          bottom: 0,
        };
      }
      const clientWidth = Math.max(els.boardScroll.clientWidth, 1);
      const clientHeight = Math.max(els.boardScroll.clientHeight, 1);
      return {
        left: 0,
        top: 0,
        right: Math.max(240, Math.round(clientWidth * 0.32)),
        bottom: Math.max(220, Math.round(clientHeight * 0.24)),
      };
    }

    function applyBoardCanvasLayout() {
      if (state.mobileLite) {
        els.board.style.setProperty('--board-gutter-left', '0px');
        els.board.style.setProperty('--board-gutter-right', '0px');
        els.board.style.setProperty('--board-gutter-top', '0px');
        els.board.style.setProperty('--board-gutter-bottom', '0px');
        return { left: 0, top: 0, right: 0, bottom: 0 };
      }
      const layout = boardCanvasLayout();
      els.board.style.setProperty('--board-gutter-left', layout.left + 'px');
      els.board.style.setProperty('--board-gutter-right', layout.right + 'px');
      els.board.style.setProperty('--board-gutter-top', layout.top + 'px');
      els.board.style.setProperty('--board-gutter-bottom', layout.bottom + 'px');
      return layout;
    }

    function boardCanvasOffsets() {
      const styles = getComputedStyle(els.board);
      return {
        left: finiteNonNegativeNumber(styles.getPropertyValue('--board-gutter-left')),
        top: finiteNonNegativeNumber(styles.getPropertyValue('--board-gutter-top')),
      };
    }

    function zoomBoardTo(value, { syncInput = false, anchor = null } = {}) {
      const previous = normalizeBoardScale(state.boardScale);
      const next = normalizeBoardScale(value);
      const targetAnchor = anchor || boardViewportAnchor();
      const anchorX = finiteNonNegativeNumber(targetAnchor.x);
      const anchorY = finiteNonNegativeNumber(targetAnchor.y);
      const previousLeft = els.boardScroll.scrollLeft;
      const previousTop = els.boardScroll.scrollTop;
      const previousOffsets = boardCanvasOffsets();
      const contentX = (previousLeft + anchorX - previousOffsets.left) / previous;
      const contentY = (previousTop + anchorY - previousOffsets.top) / previous;
      applyBoardScale(next, { syncInput });
      requestAnimationFrame(() => {
        const nextOffsets = boardCanvasOffsets();
        clampBoardScroll(
          nextOffsets.left + (contentX * next) - anchorX,
          nextOffsets.top + (contentY * next) - anchorY,
        );
      });
      return next;
    }

    function mountStatusLine() {
      if (!els.statusLine || els.statusLine.parentElement !== els.boardScroll) return;
      if (els.topbarStatusHost) {
        els.topbarStatusHost.appendChild(els.statusLine);
        return;
      }
      if (!els.boardScroll) return;
      const host = document.createElement('div');
      host.className = 'status-shell';
      els.boardScroll.parentElement.insertBefore(host, els.boardScroll);
      host.appendChild(els.statusLine);
    }

    function primeBoardViewport() {
      if (state.mobileLite) {
        state.boardViewportPrimed = true;
        return;
      }
      if (state.boardViewportPrimed) return;
      const layout = applyBoardCanvasLayout();
      const scrollWidth = els.boardScroll.scrollWidth;
      const clientWidth = els.boardScroll.clientWidth;
      const scrollHeight = els.boardScroll.scrollHeight;
      const clientHeight = els.boardScroll.clientHeight;
      if (scrollWidth > clientWidth || scrollHeight > clientHeight) {
        clampBoardScroll(
          Math.max(0, layout.left),
          Math.max(0, layout.top),
        );
      }
      state.boardViewportPrimed = true;
    }

    function beginBoardPan(event) {
      if (state.mobileLite) return;
      if (event.button !== 0) return;
      if (!(event.target instanceof HTMLElement)) return;
      if (event.target.closest('.card, .sticky, .sticky__close, button, .btn, .gear-button, .tab-btn, input, textarea, select, a, [contenteditable="true"]')) return;
      state.boardPan.active = true;
      state.boardPan.pointerId = event.pointerId;
      state.boardPan.startX = event.clientX;
      state.boardPan.startY = event.clientY;
      state.boardPan.scrollLeft = els.boardScroll.scrollLeft;
      state.boardPan.scrollTop = els.boardScroll.scrollTop;
      state.boardPan.moved = false;
      els.boardScroll.classList.add('is-panning');
      els.boardScroll.setPointerCapture(event.pointerId);
      event.preventDefault();
    }

    function moveBoardPan(event) {
      if (state.mobileLite) return;
      if (!state.boardPan.active || state.boardPan.pointerId !== event.pointerId) return;
      const dx = event.clientX - state.boardPan.startX;
      const dy = event.clientY - state.boardPan.startY;
      if (!state.boardPan.moved && Math.abs(dx) + Math.abs(dy) > 4) state.boardPan.moved = true;
      if (!state.boardPan.moved) return;
      clampBoardScroll(state.boardPan.scrollLeft - dx, state.boardPan.scrollTop - dy);
      event.preventDefault();
    }

    function endBoardPan(event) {
      if (state.mobileLite) return;
      if (!state.boardPan.active || state.boardPan.pointerId !== event.pointerId) return;
      state.boardPan.active = false;
      state.boardPan.pointerId = null;
      els.boardScroll.classList.remove('is-panning');
      try {
        if (els.boardScroll.hasPointerCapture(event.pointerId)) {
          els.boardScroll.releasePointerCapture(event.pointerId);
        }
      } catch (error) {
        // Pointer capture can disappear if the browser cancels the gesture.
      }
    }

    function secondsToParts(total) {
      const safe = finiteNonNegativeNumber(total);
      if (!safe) {
        return { days: 0, hours: 0, minutes: 0, seconds: 0 };
      }
      const roundedHours = Math.max(1, Math.ceil(safe / 3600));
      return {
        days: Math.floor(roundedHours / 24),
        hours: roundedHours % 24,
        minutes: 0,
        seconds: 0,
      };
    }

    function cardTimerState(card, { isNew = false } = {}) {
      const explicit = String(card?.timer_state || '').trim().toLowerCase();
      if (explicit === 'inactive' || explicit === 'running') return explicit;
      return isNew || !card?.id ? 'inactive' : 'running';
    }

    function cardTimerIsRunning(card, options = {}) {
      return cardTimerState(card, options) === 'running';
    }

    function timerRemainingSeconds(card, nowMs = Date.now()) {
      if (!cardTimerIsRunning(card)) return 0;
      const deadlineMs = Date.parse(String(card?.deadline_timestamp || ''));
      if (!Number.isFinite(deadlineMs)) return Math.max(0, finiteNumber(card?.remaining_seconds));
      return Math.max(0, Math.floor((deadlineMs - nowMs) / 1000));
    }

    function timerRemainingText(seconds) {
      const safe = Math.max(0, Math.floor(finiteNonNegativeNumber(seconds)));
      const days = Math.floor(safe / 86400);
      const hours = Math.floor((safe % 86400) / 3600);
      const minutes = Math.floor((safe % 3600) / 60);
      const secs = safe % 60;
      const time = String(hours).padStart(2, '0') + ':' + String(minutes).padStart(2, '0') + ':' + String(secs).padStart(2, '0');
      return (days > 0 ? days + 'д ' : '') + time;
    }

    function timerVisualState(card, nowMs = Date.now()) {
      const total = Math.max(1, finiteNumber(card?.deadline_total_seconds, 86400));
      const remaining = timerRemainingSeconds(card, nowMs);
      const remainingRatio = Math.max(0, Math.min(1, remaining / total));
      const progressRatio = Math.max(0, Math.min(1, 1 - remainingRatio));
      const bucket = Math.max(0, Math.min(20, Math.floor(progressRatio * 20)));
      const ratio = bucket / 20;
      const rgb = [
        Math.round(83 + ((212 - 83) * ratio)),
        Math.round(191 + ((98 - 191) * ratio)),
        Math.round(122 + ((98 - 122) * ratio)),
      ];
      let status = 'ok';
      if (remaining <= 0) status = 'expired';
      else if (remainingRatio <= 0.15) status = 'critical';
      else if (remainingRatio <= 0.6) status = 'warning';
      const indicator = status === 'warning' ? 'yellow' : (status === 'critical' || status === 'expired' ? 'red' : 'green');
      return {
        remaining,
        remainingRatio,
        progressRatio,
        bucket,
        step: bucket * 5,
        status,
        indicator,
        blinking: remaining <= 0 || remainingRatio <= 0.05,
        border: 'rgba(' + rgb.join(', ') + ', ' + (0.34 + (ratio * 0.54)).toFixed(3) + ')',
        ring: 'rgba(' + rgb.join(', ') + ', ' + (0.08 + (ratio * 0.26)).toFixed(3) + ')',
        glow: 'rgba(' + rgb.join(', ') + ', ' + (0.04 + (ratio * 0.24)).toFixed(3) + ')',
      };
    }

    function refreshBoardTimerVisuals() {
      if (document.hidden || !state.snapshot?.cards) return;
      const nowMs = Date.now();
      const articlesById = new Map();
      els.board?.querySelectorAll('.card[data-card-id]').forEach((article) => {
        const id = article.dataset.cardId;
        const articles = articlesById.get(id);
        if (articles) articles.push(article);
        else articlesById.set(id, [article]);
      });
      state.snapshot.cards.forEach((card) => {
        if (!cardTimerIsRunning(card)) return;
        const visual = timerVisualState(card, nowMs);
        card.remaining_seconds = visual.remaining;
        card.remaining_ratio = visual.remainingRatio;
        card.deadline_progress_ratio = visual.progressRatio;
        card.deadline_progress_bucket = visual.bucket;
        card.deadline_progress_step_percent = visual.step;
        card.status = visual.status;
        card.indicator = visual.indicator;
        card.is_blinking = visual.blinking;
        card.deadline_heat_border_color = visual.border;
        card.deadline_heat_ring_color = visual.ring;
        card.deadline_heat_glow_color = visual.glow;
        const articles = articlesById.get(String(card.id || ''));
        if (!articles) return;
        const timerTitle = 'Таймер: ' + timerRemainingText(visual.remaining);
        const bucket = String(visual.bucket);
        const blink = String(visual.blinking);
        articles.forEach((article) => {
          const lamp = article.querySelector('.lamp');
          if (article.dataset.deadlineBucket !== bucket || article.dataset.timerState !== 'running') {
            article.dataset.timerState = 'running';
            article.dataset.deadlineBucket = bucket;
            article.dataset.deadlineStep = String(visual.step);
            article.style.setProperty('--deadline-heat-border', visual.border);
            article.style.setProperty('--deadline-heat-ring', visual.ring);
            article.style.setProperty('--deadline-heat-glow', visual.glow);
          }
          if (article.dataset.status !== visual.status) article.dataset.status = visual.status;
          if (article.dataset.blink !== blink) article.dataset.blink = blink;
          if (article.dataset.indicator !== visual.indicator) article.dataset.indicator = visual.indicator;
          if (!lamp) return;
          if (lamp.dataset.indicator !== visual.indicator) lamp.dataset.indicator = visual.indicator;
          if (lamp.title !== timerTitle) {
            lamp.title = timerTitle;
            lamp.setAttribute('aria-label', timerTitle);
          }
        });
      });
    }

    function startCardTimerVisualTicker() {
      if (state.cardTimerTickHandle) window.clearInterval(state.cardTimerTickHandle);
      state.cardTimerTickHandle = window.setInterval(() => {
        refreshBoardTimerVisuals();
        if (els.cardModal?.classList.contains('is-open')) renderSignalPreview();
      }, 1000);
    }

    function selectedTimerTotalSeconds() {
      const draft = deadlineInput();
      return (draft.days * 86400) + (draft.hours * 3600) + (draft.minutes * 60) + draft.seconds;
    }

    function deadlineInput() {
      return {
        days: clampSignalPart('days', els.signalDays.value),
        hours: clampSignalPart('hours', els.signalHours.value),
        minutes: 0,
        seconds: 0,
      };
    }

    function renderCardTimerControls() {
      const running = state.cardTimerState === 'running';
      const creating = !state.editingId;
      if (els.signalState) {
        els.signalState.dataset.state = state.cardTimerState;
        els.signalState.textContent = running ? 'ИДЁТ' : 'ВЫКЛ';
      }
      const splitActions = running && !creating;
      if (els.signalActions) {
        els.signalActions.dataset.layout = splitActions ? 'split' : 'single';
      }
      if (els.signalStartButton) {
        els.signalStartButton.hidden = running && creating;
        els.signalStartButton.textContent = 'ЗАПУСТИТЬ';
        els.signalStartButton.disabled = state.cardTimerSaving;
      }
      if (els.signalStopButton) {
        els.signalStopButton.hidden = !running;
        els.signalStopButton.textContent = creating ? 'ОТМЕНИТЬ' : 'СТОП';
        els.signalStopButton.disabled = state.cardTimerSaving;
      }
    }

    function applyCardTimerOperationResult(card) {
      if (!card?.id) return;
      applySavedCardLocalPatch(card);
      state.activeCard = card;
      state.activeCardIsFull = true;
      state.cardTimerState = cardTimerState(card);
      const parts = secondsToParts(card.deadline_total_seconds ?? 86400);
      els.signalDays.value = parts.days;
      els.signalHours.value = parts.hours;
      renderSignalPreview();
      syncCardSaveDirtyState();
    }

    async function executeCardTimerAction(action, deadline = '') {
      if (state.cardTimerSaving) return;
      const context = beginCardScopedRequest('cardTimerRequest');
      if (!context) return;
      const starting = action === 'start';
      state.cardTimerSaving = true;
      renderCardTimerControls();
      try {
        const data = await api(starting ? '/api/start_card_timer' : '/api/stop_card_timer', {
          method: 'POST',
          body: {
            card_id: context.cardId,
            ...(starting ? { deadline } : {}),
            expected_updated_at: context.expectedUpdatedAt,
            actor_name: context.actorName,
            source: 'ui',
          },
        });
        if (!context.isCurrent()) return;
        if (data?.card && String(data.card.id || '').trim() === context.cardId) {
          applyCardTimerOperationResult(data.card);
        }
        setStatus(
          starting
            ? (data?.meta?.action === 'restarted' ? 'ТАЙМЕР ПЕРЕЗАПУЩЕН.' : 'ТАЙМЕР ЗАПУЩЕН.')
            : 'ТАЙМЕР ОСТАНОВЛЕН.',
          false,
        );
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        if (finishCardScopedRequest(context)) {
          state.cardTimerSaving = false;
          renderCardTimerControls();
        }
      }
    }

    async function startCardTimerFromPanel() {
      const deadline = deadlineInput();
      if (selectedTimerTotalSeconds() <= 0) {
        setStatus('УКАЖИТЕ ДЛИТЕЛЬНОСТЬ ТАЙМЕРА БОЛЬШЕ НУЛЯ.', true);
        return;
      }
      if (!state.editingId) {
        state.cardTimerState = 'running';
        renderSignalPreview();
        scheduleCardSaveDirtyStateSync();
        setStatus('ТАЙМЕР ЗАПУСТИТСЯ ПОСЛЕ СОХРАНЕНИЯ КАРТОЧКИ.', false);
        return;
      }
      return executeCardTimerAction('start', deadline);
    }

    async function stopCardTimerFromPanel() {
      if (!state.editingId) {
        state.cardTimerState = 'inactive';
        renderSignalPreview();
        scheduleCardSaveDirtyStateSync();
        setStatus('ЗАПУСК ТАЙМЕРА ОТМЕНЁН.', false);
        return;
      }
      return executeCardTimerAction('stop');
    }

    function clampSignalPart(kind, value) {
      const limit = kind === 'days' ? 365 : 23;
      return Math.max(0, Math.min(limit, finiteNumber(value)));
    }

    function setSignalPartValue(kind, value) {
      const input = kind === 'days' ? els.signalDays : els.signalHours;
      if (!input) return;
      const nextValue = clampSignalPart(kind, finiteNumber(value));
      input.value = String(nextValue);
    }

    function signalPartValue(kind) {
      const input = kind === 'days' ? els.signalDays : els.signalHours;
      return clampSignalPart(kind, finiteNumber(input?.value));
    }

    function adjustSignalPart(kind, delta) {
      setSignalPartValue(kind, signalPartValue(kind) + finiteNumber(delta));
      renderSignalPreview();
      scheduleCardSaveDirtyStateSync();
    }

    function stickyDeadlineInput() {
      return {
        days: clampSignalPart('days', els.stickyDays.value),
        hours: clampSignalPart('hours', els.stickyHours.value),
        minutes: 0,
        seconds: 0,
      };
    }

    function durationToFull(total) {
      const parts = secondsToParts(total);
      return String(parts.days).padStart(2, '0') + 'Д ' + String(parts.hours).padStart(2, '0') + 'Ч';
    }

    function durationToMarkup(total, alwaysShowDays = false) {
      const parts = secondsToParts(total);
      const groups = [];
      if (alwaysShowDays || parts.days > 0) {
        groups.push('<span class="time-readout__group"><span class="time-readout__num">' + String(parts.days).padStart(2, '0') + '</span><span class="time-readout__unit">Д</span></span>');
      }
      groups.push('<span class="time-readout__group"><span class="time-readout__num">' + String(parts.hours).padStart(2, '0') + '</span><span class="time-readout__unit">Ч</span></span>');
      return '<span class="time-readout">' + groups.join('') + '</span>';
    }

    function timerRemainingToMarkup(total) {
      const safe = Math.max(0, Math.floor(finiteNonNegativeNumber(total)));
      const days = Math.floor(safe / 86400);
      const hours = Math.floor((safe % 86400) / 3600);
      const minutes = Math.floor((safe % 3600) / 60);
      const seconds = safe % 60;
      const groups = [];
      if (days > 0) {
        groups.push('<span class="time-readout__group"><span class="time-readout__num">' + days + '</span><span class="time-readout__unit">Д</span></span>');
      }
      groups.push('<span class="time-readout__clock">' + String(hours).padStart(2, '0') + ':' + String(minutes).padStart(2, '0') + ':' + String(seconds).padStart(2, '0') + '</span>');
      return '<span class="time-readout">' + groups.join('') + '</span>';
    }

    function cardHeading(card) {
      const vehicle = String(card?.vehicle || '').trim();
      const title = String(card?.title || '').trim();
      if (vehicle && title && title.toLowerCase().includes(vehicle.toLowerCase())) return title;
      if (vehicle && title) return vehicle + ' / ' + title;
      return title || vehicle || 'Без названия';
    }

    function cardModalHeading(card) {
      const vehicle = String(card?.vehicle || '').trim();
      const profileVehicle = vehicleDisplayFromProfile(card?.vehicle_profile || {});
      return vehicle || profileVehicle || 'Без марки / модели';
    }

    function limitCardModalHeading(value, maxLength = 92) {
      const text = String(value || '').trim();
      if (!text) return 'Рабочая карточка';
      if (text.length <= maxLength) return text;
      return text.slice(0, Math.max(0, maxLength - 1)).trimEnd() + '…';
    }

    function syncCardDescriptionHeight() {
      const editor = els.cardDescriptionEditor;
      if (!editor) return;
      const style = window.getComputedStyle(editor);
      const lineHeight = Math.max(22, cssPixelNumber(style.lineHeight, 24));
      const paddingTop = cssPixelNumber(style.paddingTop);
      const paddingBottom = cssPixelNumber(style.paddingBottom);
      const borderTop = cssPixelNumber(style.borderTopWidth);
      const borderBottom = cssPixelNumber(style.borderBottomWidth);
      const chromeHeight = paddingTop + paddingBottom + borderTop + borderBottom;
      const text = String(els.cardDescription?.value || editor.innerText || '').trim();
      const lineCount = text ? text.split(/\r?\n/).length : 0;
      const preferredRows = text ? Math.max(8, Math.min(12, lineCount + 2)) : 7;
      const preferredHeight = Math.round(preferredRows * lineHeight + chromeHeight);
      const configuredTargetHeight = cssPixelNumber(style.getPropertyValue('--card-description-target-height'));
      const configuredMaxHeight = cssPixelNumber(style.getPropertyValue('--card-description-max-height'), 620);
      const overviewPanel = editor.closest('[data-panel="overview"]');
      const overviewMain = editor.closest('.overview-main');
      const overviewGrid = overviewMain?.querySelector('.grid--overview');
      const overviewMeta = overviewMain?.querySelector('.overview-main__meta');
      const descriptionHead = editor.closest('.field--description')?.querySelector('.description-field-head');
      const mainStyle = overviewMain ? window.getComputedStyle(overviewMain) : null;
      const mainGap = mainStyle ? cssPixelNumber(mainStyle.rowGap || mainStyle.gap) : 0;
      const metaStyle = overviewMeta ? window.getComputedStyle(overviewMeta) : null;
      const configuredMetaReserve = metaStyle ? cssPixelNumber(metaStyle.getPropertyValue('--card-meta-panel-height')) : 0;
      const measuredMetaReserve = overviewMeta?.getBoundingClientRect().height || 0;
      const metaReserveHeight = configuredMetaReserve > 0 ? configuredMetaReserve : measuredMetaReserve;
      const reserveHeight =
        (overviewGrid?.getBoundingClientRect().height || 0) +
        metaReserveHeight +
        (descriptionHead?.getBoundingClientRect().height || 0) +
        mainGap * 3 +
        18;
      const overviewHeight = overviewPanel?.clientHeight || 0;
      const reservedMaxHeight = overviewHeight > reserveHeight ? overviewHeight - reserveHeight : Infinity;
      const viewportLimit = configuredMaxHeight > 0 ? configuredMaxHeight : 620;
      const viewportMaxHeight = Math.min(window.innerHeight * 0.48, viewportLimit);
      const maxHeight = Math.max(preferredHeight, Math.min(viewportMaxHeight, reservedMaxHeight));
      const targetHeight = configuredTargetHeight > 0 ? Math.min(configuredTargetHeight, maxHeight) : preferredHeight;
      editor.style.height = 'auto';
      editor.style.height = Math.max(targetHeight, Math.min(editor.scrollHeight, maxHeight)) + 'px';
    }

    function stickyPayload() {
      return {
        actor_name: state.actor,
        source: 'ui',
        text: els.stickyText.value.trim(),
        deadline: stickyDeadlineInput(),
      };
    }

    function stickyRenderPosition(value, scale = normalizeBoardScale(state.boardScale)) {
      return Math.max(0, Math.round(finiteNumber(value) * normalizeBoardScale(scale)));
    }

    function stickyDurationMarkup(sticky) {
      return durationToMarkup(sticky.remaining_seconds ?? 0, true);
    }

    function stickyToStyle(sticky) {
      const scale = normalizeBoardScale(state.boardScale);
      const left = stickyRenderPosition(sticky.x, scale);
      const top = stickyRenderPosition(sticky.y, scale);
      const opacity = Math.min(1, Math.max(0.2, finiteNumber(sticky.opacity, 0.9)));
      const toneClass = opacity <= 0.6 ? 'high' : (opacity <= 0.75 ? 'mid' : 'low');
      return { left, top, opacity, toneClass };
    }

    function getStickyComposerPlacement() {
      const scale = normalizeBoardScale(state.boardScale);
      const left = (els.boardScroll.scrollLeft + Math.min(220, els.boardScroll.clientWidth * 0.22)) / scale;
      const top = (els.boardScroll.scrollTop + Math.min(140, els.boardScroll.clientHeight * 0.16)) / scale;
      return {
        x: Math.max(0, Math.round(left)),
        y: Math.max(0, Math.round(top)),
      };
    }

    function stickyHtml(sticky) {
      const style = stickyToStyle(sticky);
      const expired = sticky.is_expired ? 'true' : 'false';
      const tone = style.toneClass;
      return '<article class="sticky" data-sticky-id="' + escapeHtml(sticky.id) + '" data-expired="' + expired + '" data-opacity="' + tone + '" style="left:' + style.left + 'px; top:' + style.top + 'px; opacity:' + style.opacity + ';">' +
        '<div class="sticky__head"><span class="sticky__pin">СТИКЕР</span><button class="sticky__close" type="button" data-delete-sticky="' + escapeHtml(sticky.id) + '" title="Удалить">?</button></div>' +
        '<div class="sticky__text">' + escapeHtml(sticky.text || 'ЗАМЕТКА') + '</div>' +
        '<div class="sticky__meta"><span>' + stickyDurationMarkup(sticky) + '</span><span>TIME</span></div>' +
        '</article>';
    }

    function adjustBoardBounds() {
      if (state.mobileLite) {
        els.board.style.minWidth = '';
        els.board.style.minHeight = '';
        return;
      }
      const scale = normalizeBoardScale(state.boardScale);
      applyBoardCanvasLayout();
      els.board.style.minWidth = '';
      els.board.style.minHeight = '';
      const naturalWidth = Math.max(els.board.scrollWidth, els.board.clientWidth);
      const naturalHeight = Math.max(els.board.scrollHeight, els.board.clientHeight);
      const stickyWidth = 240;
      const stickyHeight = 152;
      const viewportSlackX = Math.max(48, Math.round(els.boardScroll.clientWidth * 0.04));
      const viewportSlackY = Math.max(32, Math.round(els.boardScroll.clientHeight * 0.03));
      let maxRight = naturalWidth + viewportSlackX;
      let maxBottom = naturalHeight + viewportSlackY;
      (state.snapshot?.stickies || []).forEach((sticky) => {
        maxRight = Math.max(maxRight, Math.round((finiteNonNegativeNumber(sticky.x) + stickyWidth + 24) * scale));
        maxBottom = Math.max(maxBottom, Math.round((finiteNonNegativeNumber(sticky.y) + stickyHeight + 24) * scale));
      });
      const detachedExtraColumn = els.board.querySelector('.column--virtual.is-detached');
      if (detachedExtraColumn instanceof HTMLElement) {
        maxRight = Math.max(
          maxRight,
          detachedExtraColumn.offsetLeft + detachedExtraColumn.offsetWidth + viewportSlackX,
        );
        maxBottom = Math.max(
          maxBottom,
          detachedExtraColumn.offsetTop + detachedExtraColumn.offsetHeight + viewportSlackY,
        );
      }
      els.board.style.minWidth = Math.max(naturalWidth, maxRight) + 'px';
      els.board.style.minHeight = Math.max(naturalHeight, maxBottom) + 'px';
      clampBoardScroll();
    }

    function renderStickies() {
      const layer = els.stickyLayer || document.getElementById('stickyLayer');
      if (!layer) return;
      els.stickyLayer = layer;
      const stickies = state.snapshot?.stickies || [];
      layer.innerHTML = stickies.length ? stickies.map(stickyHtml).join('') : '';
      adjustBoardBounds();
    }

    function renderSignalPreview() {
      const draft = deadlineInput();
      const total = (draft.days * 86400) + (draft.hours * 3600) + (draft.minutes * 60) + draft.seconds;
      const days = signalPartValue('days');
      const hours = signalPartValue('hours');
      if (els.signalDaysDecrementButton) els.signalDaysDecrementButton.disabled = state.cardTimerSaving || signalPartValue('days') <= 0;
      if (els.signalDaysIncrementButton) els.signalDaysIncrementButton.disabled = state.cardTimerSaving || signalPartValue('days') >= 365;
      if (els.signalHoursDecrementButton) els.signalHoursDecrementButton.disabled = state.cardTimerSaving || signalPartValue('hours') <= 0;
      if (els.signalHoursIncrementButton) els.signalHoursIncrementButton.disabled = state.cardTimerSaving || signalPartValue('hours') >= 23;
      if (els.signalDaysValue) els.signalDaysValue.value = String(days);
      if (els.signalHoursValue) els.signalHoursValue.value = String(hours);
      const showLiveRemaining = state.cardTimerState === 'running' && state.editingId && state.activeCard;
      els.signalPreview.innerHTML = showLiveRemaining
        ? timerRemainingToMarkup(timerRemainingSeconds(state.activeCard))
        : durationToMarkup(total, true);
      renderCardTimerControls();
    }

    function normalizeTagColor(color) {
      const value = String(color || '').trim().toLowerCase();
      return TAG_COLOR_OPTIONS.some((item) => item.value === value) ? value : 'green';
    }

    function normalizeDraftTag(raw, fallbackColor = 'green') {
      if (raw === null || raw === undefined) return null;
      if (typeof raw === 'string') {
        const label = raw.trim().toUpperCase();
        return label ? { label, color: normalizeTagColor(fallbackColor) } : null;
      }
      const label = String(raw.label || '').trim().toUpperCase();
      if (!label) return null;
      return { label, color: normalizeTagColor(raw.color || fallbackColor) };
    }

    function normalizeUiTags(items, fallbackColor = 'green', limit = CARD_TAG_LIMIT) {
      if (!Array.isArray(items)) return [];
      const tagsByLabel = new Map();
      items.forEach((item) => {
        const normalized = normalizeDraftTag(item, fallbackColor);
        if (!normalized) return;
        tagsByLabel.set(normalized.label, normalized);
      });
      return Array.from(tagsByLabel.values()).slice(0, Math.max(1, finiteNumber(limit, 1)));
    }

    function normalizeDraftTags(items, fallbackColor = 'green') {
      return normalizeUiTags(items, fallbackColor, CARD_STORED_TAG_LIMIT);
    }

    function isSystemCardTag(tag) {
      return String(tag?.label ?? tag ?? '').trim().toUpperCase() === READY_CARD_TAG_LABEL;
    }

    function cardManualTagCount(tags = state.draftTags) {
      return normalizeDraftTags(tags).filter((tag) => !isSystemCardTag(tag)).length;
    }

    function normalizeExtraBoardColumnTagLabel(value) {
      const normalized = String(value || '')
        .replace(/,/g, ' ')
        .trim()
        .replace(/\s+/g, ' ')
        .toUpperCase();
      return normalized || EXTRA_BOARD_COLUMN_DEFAULT_TAG_LABEL;
    }

    function normalizeExtraBoardColumnTagColor(value) {
      const normalized = String(value || '').trim().toLowerCase();
      return TAG_COLOR_OPTIONS.some((item) => item.value === normalized)
        ? normalized
        : EXTRA_BOARD_COLUMN_DEFAULT_TAG_COLOR;
    }

    function defaultPersonalBoardPreferences() {
      return {
        extra_column: {
          is_open: false,
          is_detached: false,
          position: { x: 0, y: 0 },
          filter: {
            tag_label: EXTRA_BOARD_COLUMN_DEFAULT_TAG_LABEL,
            tag_color: EXTRA_BOARD_COLUMN_DEFAULT_TAG_COLOR,
          },
        },
        parts_store_column: { is_open: true },
      };
    }

    function normalizePersonalBoardPreferences(value) {
      const defaults = defaultPersonalBoardPreferences();
      const source = value && typeof value === 'object' ? value : {};
      const rawExtraColumn = source.extra_column && typeof source.extra_column === 'object'
        ? source.extra_column
        : {};
      const rawFilter = rawExtraColumn.filter && typeof rawExtraColumn.filter === 'object'
        ? rawExtraColumn.filter
        : {};
      return {
        extra_column: {
          is_open: rawExtraColumn.is_open === true,
          is_detached: rawExtraColumn.is_detached === true,
          position: {
            x: Math.max(0, Math.round(finiteNumber(rawExtraColumn.position?.x, defaults.extra_column.position.x))),
            y: Math.max(0, Math.round(finiteNumber(rawExtraColumn.position?.y, defaults.extra_column.position.y))),
          },
          filter: {
            tag_label: normalizeExtraBoardColumnTagLabel(rawFilter.tag_label || defaults.extra_column.filter.tag_label),
            tag_color: normalizeExtraBoardColumnTagColor(rawFilter.tag_color || defaults.extra_column.filter.tag_color),
          },
        },
        parts_store_column: { is_open: source.parts_store_column?.is_open !== false },
      };
    }

    function personalBoardPreferences() {
      return normalizePersonalBoardPreferences(
        state.personalBoardPreferences || state.operatorProfile?.board_preferences,
      );
    }

    function extraBoardColumnPreferences() {
      return personalBoardPreferences().extra_column;
    }

    function extraBoardColumnIsOpen() {
      return Boolean(extraBoardColumnPreferences().is_open);
    }

    function partsStoreColumnIsOpen() {
      return Boolean(personalBoardPreferences().parts_store_column.is_open);
    }

    function extraBoardColumnIsDetached() {
      return Boolean(extraBoardColumnPreferences().is_detached);
    }

    function applyPersonalBoardPreferences(preferences) {
      const normalized = normalizePersonalBoardPreferences(preferences);
      state.personalBoardPreferences = normalized;
      if (state.operatorProfile && typeof state.operatorProfile === 'object') {
        state.operatorProfile = { ...state.operatorProfile, board_preferences: normalized };
      }
      return normalized;
    }

    function cardMatchesExtraBoardColumn(card) {
      if (!card || card.archived || card.column === PARTS_STORE_COLUMN_ID) return false;
      const filter = extraBoardColumnPreferences().filter;
      return normalizeDraftTags(card.tag_items || card.tags || []).some((tag) =>
        tag.label === filter.tag_label && tag.color === filter.tag_color
      );
    }

    function extraBoardColumnCards(snapshot) {
      return sortBoardCards((snapshot?.cards || []).filter((card) => cardMatchesExtraBoardColumn(card)));
    }

    function extraBoardColumnTagSuggestions() {
      const labels = new Set();
      (state.snapshot?.cards || []).forEach((card) => {
        if (card?.archived) return;
        normalizeDraftTags(card.tag_items || card.tags || []).forEach((tag) => labels.add(tag.label));
      });
      labels.add(extraBoardColumnPreferences().filter.tag_label);
      return Array.from(labels).sort((left, right) => left.localeCompare(right, 'ru'));
    }

    function syncExtraBoardColumnSettingsForm() {
      const settings = extraBoardColumnPreferences();
      const filter = settings.filter;
      const saving = Boolean(state.extraBoardColumnSaving);
      if (els.extraBoardColumnToggleButton) {
        els.extraBoardColumnToggleButton.textContent = settings.is_open ? 'СКРЫТЬ ДОП. КОЛОНКУ' : 'ОТКРЫТЬ ДОП. КОЛОНКУ';
        els.extraBoardColumnToggleButton.disabled = saving;
      }
      if (els.partsStoreColumnToggleButton) {
        els.partsStoreColumnToggleButton.textContent = partsStoreColumnIsOpen()
          ? 'СКРЫТЬ МАГАЗИН АВТОЗАПЧАСТЕЙ' : 'ОТКРЫТЬ МАГАЗИН АВТОЗАПЧАСТЕЙ';
        els.partsStoreColumnToggleButton.disabled = saving;
      }
      if (els.extraBoardColumnFilterButton) {
        els.extraBoardColumnFilterButton.disabled = saving;
        els.extraBoardColumnFilterButton.setAttribute('aria-expanded', state.extraBoardColumnSettingsOpen ? 'true' : 'false');
      }
      if (els.extraBoardColumnFilterPanel) {
        els.extraBoardColumnFilterPanel.hidden = !state.extraBoardColumnSettingsOpen;
      }
      if (els.extraBoardColumnTagLabelInput) {
        els.extraBoardColumnTagLabelInput.value = filter.tag_label;
        els.extraBoardColumnTagLabelInput.disabled = saving;
      }
      if (els.extraBoardColumnTagColorSelect) {
        els.extraBoardColumnTagColorSelect.value = filter.tag_color;
        els.extraBoardColumnTagColorSelect.disabled = saving;
      }
      if (els.extraBoardColumnTagSuggestions) {
        els.extraBoardColumnTagSuggestions.innerHTML = extraBoardColumnTagSuggestions()
          .map((label) => '<option value="' + escapeHtml(label) + '"></option>')
          .join('');
      }
      if (els.extraBoardColumnFilterSaveButton) els.extraBoardColumnFilterSaveButton.disabled = saving;
    }

    async function savePersonalBoardPreferences(preferences, { statusMessage = '' } = {}) {
      if (!requireOperatorSession()) return false;
      if (state.extraBoardColumnSaving) return false;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const isCurrentViewer = () => (
        viewerStateGeneration === state.viewerStateGeneration
        && operatorSessionToken === state.operatorSessionToken
      );
      const nextPreferences = normalizePersonalBoardPreferences(preferences);
      state.extraBoardColumnSaving = true;
      syncExtraBoardColumnSettingsForm();
      try {
        const data = await api('/api/update_personal_board_preferences', {
          method: 'POST',
          body: { board_preferences: nextPreferences, source: 'ui' },
        });
        if (!isCurrentViewer()) return false;
        state.personalBoardPreferencesRevision += 1;
        applyPersonalBoardPreferences(data?.board_preferences || nextPreferences);
        renderBoard();
        if (statusMessage) setStatus(statusMessage, false);
        return true;
      } catch (error) {
        if (!isCurrentViewer()) return false;
        setStatus(error.message, true);
        return false;
      } finally {
        if (isCurrentViewer()) {
          state.extraBoardColumnSaving = false;
          syncExtraBoardColumnSettingsForm();
        }
      }
    }

    async function toggleExtraBoardColumn() {
      const nextPreferences = personalBoardPreferences();
      nextPreferences.extra_column.is_open = !nextPreferences.extra_column.is_open;
      const statusMessage = nextPreferences.extra_column.is_open
        ? 'ДОПОЛНИТЕЛЬНАЯ КОЛОНКА ОТКРЫТА.'
        : 'ДОПОЛНИТЕЛЬНАЯ КОЛОНКА СКРЫТА.';
      await savePersonalBoardPreferences(nextPreferences, { statusMessage });
    }

    async function togglePartsStoreColumn() {
      const nextPreferences = personalBoardPreferences();
      nextPreferences.parts_store_column.is_open = !nextPreferences.parts_store_column.is_open;
      await savePersonalBoardPreferences(nextPreferences, {
        statusMessage: nextPreferences.parts_store_column.is_open
          ? 'КОЛОНКА МАГАЗИНА ОТКРЫТА.' : 'КОЛОНКА МАГАЗИНА СКРЫТА.',
      });
    }

    function toggleExtraBoardColumnFilterSettings() {
      state.extraBoardColumnSettingsOpen = !state.extraBoardColumnSettingsOpen;
      syncExtraBoardColumnSettingsForm();
      if (state.extraBoardColumnSettingsOpen) {
        requestAnimationFrame(() => els.extraBoardColumnTagLabelInput?.focus());
      }
    }

    async function saveExtraBoardColumnFilterSettings() {
      const nextPreferences = personalBoardPreferences();
      nextPreferences.extra_column.filter = {
        tag_label: normalizeExtraBoardColumnTagLabel(els.extraBoardColumnTagLabelInput?.value),
        tag_color: normalizeExtraBoardColumnTagColor(els.extraBoardColumnTagColorSelect?.value),
      };
      await savePersonalBoardPreferences(nextPreferences, { statusMessage: 'ФИЛЬТР ДОПОЛНИТЕЛЬНОЙ КОЛОНКИ СОХРАНЁН.' });
    }

    async function toggleExtraBoardColumnDetached() {
      const nextPreferences = personalBoardPreferences();
      const nextDetached = !nextPreferences.extra_column.is_detached;
      if (nextDetached) {
        const section = els.board?.querySelector('[data-virtual-column="extra"]');
        const scale = normalizeBoardScale(state.boardScale);
        nextPreferences.extra_column.position = {
          x: Math.max(0, Math.round(finiteNumber(section?.offsetLeft, 0) / scale)),
          y: Math.max(0, Math.round(finiteNumber(section?.offsetTop, 0) / scale)),
        };
      }
      nextPreferences.extra_column.is_detached = nextDetached;
      await savePersonalBoardPreferences(nextPreferences, {
        statusMessage: nextDetached
          ? 'ДОПОЛНИТЕЛЬНАЯ КОЛОНКА ОТКРЕПЛЕНА.'
          : 'ДОПОЛНИТЕЛЬНАЯ КОЛОНКА ВОЗВРАЩЕНА В РЯД.',
      });
    }

    function beginExtraBoardColumnDrag(event) {
      if (state.mobileLite || !extraBoardColumnIsDetached()) return;
      if (event.button !== 0 || !(event.target instanceof HTMLElement)) return;
      const handle = event.target.closest('[data-extra-column-drag-handle]');
      if (!(handle instanceof HTMLElement)) return;
      const position = extraBoardColumnPreferences().position;
      state.extraBoardColumnDrag = {
        active: true,
        pointerId: event.pointerId,
        startClientX: event.clientX,
        startClientY: event.clientY,
        startX: finiteNonNegativeNumber(position.x),
        startY: finiteNonNegativeNumber(position.y),
        moved: false,
      };
      els.board?.querySelector('[data-virtual-column="extra"]')?.classList.add('is-dragging');
      event.preventDefault();
      event.stopPropagation();
    }

    function extraBoardColumnDragPosition(event, drag = state.extraBoardColumnDrag) {
      const scale = normalizeBoardScale(state.boardScale);
      return {
        x: Math.max(0, Math.round(drag.startX + ((event.clientX - drag.startClientX) / scale))),
        y: Math.max(0, Math.round(drag.startY + ((event.clientY - drag.startClientY) / scale))),
      };
    }

    function moveExtraBoardColumnDrag(event) {
      const drag = state.extraBoardColumnDrag;
      if (!drag.active || drag.pointerId !== event.pointerId) return;
      const dx = event.clientX - drag.startClientX;
      const dy = event.clientY - drag.startClientY;
      if (!drag.moved && Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
      if (!drag.moved) return;
      const position = extraBoardColumnDragPosition(event, drag);
      const scale = normalizeBoardScale(state.boardScale);
      const section = els.board?.querySelector('[data-virtual-column="extra"]');
      if (section instanceof HTMLElement) {
        section.style.left = Math.round(position.x * scale) + 'px';
        section.style.top = Math.round(position.y * scale) + 'px';
      }
      adjustBoardBounds();
      event.preventDefault();
    }

    async function endExtraBoardColumnDrag(event) {
      const drag = state.extraBoardColumnDrag;
      if (!drag.active || drag.pointerId !== event.pointerId) return;
      state.extraBoardColumnDrag = {
        active: false,
        pointerId: null,
        startClientX: 0,
        startClientY: 0,
        startX: 0,
        startY: 0,
        moved: false,
      };
      els.board?.querySelector('[data-virtual-column="extra"]')?.classList.remove('is-dragging');
      if (!drag.moved) return;
      const nextPreferences = personalBoardPreferences();
      nextPreferences.extra_column.position = extraBoardColumnDragPosition(event, drag);
      await savePersonalBoardPreferences(nextPreferences, {
        statusMessage: 'ПОЛОЖЕНИЕ ДОПОЛНИТЕЛЬНОЙ КОЛОНКИ СОХРАНЕНО.',
      });
    }

    function normalizeRepairOrderTags(items, fallbackColor = 'green') {
      return normalizeUiTags(items, fallbackColor, REPAIR_ORDER_TAG_LIMIT);
    }

    function upsertDraftTag(tag) {
      const normalized = normalizeDraftTag(tag, state.draftTagColor);
      if (!normalized) return false;
      const exists = state.draftTags.some((item) => item.label === normalized.label);
      const manualTagLimitReached = cardManualTagCount() >= CARD_TAG_LIMIT;
      if (!exists && !isSystemCardTag(normalized) && manualTagLimitReached) {
        setStatus('НА КАРТОЧКЕ МОЖЕТ БЫТЬ НЕ БОЛЕЕ 3 МЕТОК.', true);
        return false;
      }
      const nextTags = normalizeDraftTags(state.draftTags.concat([normalized]), state.draftTagColor);
      state.draftTags = nextTags;
      return true;
    }

    function renderTagColorPicker() {
      els.tagColorPicker.innerHTML = TAG_COLOR_OPTIONS.map((option) => {
        const activeClass = option.value === state.draftTagColor ? ' is-active' : '';
        return '<button class="tag-color-option' + activeClass + '" type="button" data-tag-color-choice="' + option.value + '" data-tag-color="' + option.value + '" title="' + option.label + '" aria-label="' + option.label + '"></button>';
      }).join('');
    }

    function addDraftTag() {
      const tag = normalizeDraftTag({ label: els.tagInput.value, color: state.draftTagColor }, state.draftTagColor);
      if (!tag) return;
      if (!upsertDraftTag(tag)) return;
      els.tagInput.value = '';
      renderColorTags();
      scheduleCardSaveDirtyStateSync();
    }

    function handleTagInputKeydown(event) {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      addDraftTag();
    }

    function addSuggestedTag(tag) {
      const normalized = normalizeDraftTag(tag, state.draftTagColor);
      if (!normalized) return;
      if (!upsertDraftTag(normalized)) return;
      renderColorTags();
      scheduleCardSaveDirtyStateSync();
    }

    function upsertRepairOrderTag(tag) {
      const normalized = normalizeDraftTag(tag, state.repairOrderTagColor);
      if (!normalized) return false;
      const exists = state.repairOrderTags.some((item) => item.label === normalized.label);
      if (!exists && state.repairOrderTags.length >= REPAIR_ORDER_TAG_LIMIT) {
        setStatus('НА ЗАКАЗ-НАРЯДЕ МОЖЕТ БЫТЬ НЕ БОЛЕЕ 5 МЕТОК.', true);
        return false;
      }
      state.repairOrderTags = normalizeRepairOrderTags(state.repairOrderTags.concat([normalized]), state.repairOrderTagColor);
      return true;
    }

    function renderRepairOrderTagColorPicker() {
      if (!els.repairOrderTagColorPicker) return;
      els.repairOrderTagColorPicker.innerHTML = TAG_COLOR_OPTIONS.map((option) => {
        const activeClass = option.value === state.repairOrderTagColor ? ' is-active' : '';
        return '<button class="tag-color-option' + activeClass + '" type="button" data-repair-order-tag-color-choice="' + option.value + '" data-tag-color="' + option.value + '" title="' + option.label + '" aria-label="' + option.label + '"></button>';
      }).join('');
    }

    function renderRepairOrderTags() {
      if (!els.repairOrderTagList || !els.repairOrderTagInput || !els.repairOrderTagAddButton) return;
      const atLimit = state.repairOrderTags.length >= REPAIR_ORDER_TAG_LIMIT;
      renderRepairOrderTagColorPicker();
      els.repairOrderTagList.innerHTML = state.repairOrderTags.length
        ? state.repairOrderTags.map((tag) => (
            '<span class="repair-order-tag-item">'
            + '<button class="tag repair-order-tag-edit" type="button" data-tag-color="' + escapeHtml(tag.color) + '" data-edit-repair-order-tag="' + escapeHtml(tag.label) + '" title="Редактировать метку"><span class="tag__dot"></span>' + escapeHtml(tag.label) + '</button>'
            + '<button class="btn btn--ghost repair-order-tag-remove" type="button" data-remove-repair-order-tag="' + escapeHtml(tag.label) + '" aria-label="Удалить метку">&times;</button>'
            + '</span>'
          )).join('')
        : '<div class="tag tag--muted">МЕТОК НЕТ</div>';
      if (els.repairOrderTagMeta) {
        els.repairOrderTagMeta.textContent = state.repairOrderTags.length + ' / ' + REPAIR_ORDER_TAG_LIMIT;
        els.repairOrderTagMeta.dataset.limitState = atLimit ? 'full' : 'open';
      }
      els.repairOrderTagInput.disabled = atLimit;
      els.repairOrderTagInput.placeholder = atLimit ? 'ЛИМИТ 5 / 5' : 'МЕТКА';
      els.repairOrderTagAddButton.disabled = atLimit;
    }

    function addRepairOrderTag() {
      const tag = normalizeDraftTag({ label: els.repairOrderTagInput?.value, color: state.repairOrderTagColor }, state.repairOrderTagColor);
      if (!tag) return;
      if (!upsertRepairOrderTag(tag)) return;
      els.repairOrderTagInput.value = '';
      renderRepairOrderTags();
      scheduleRepairOrderSaveDirtyStateSync();
    }

    function editRepairOrderTag(label) {
      const tagLabel = String(label || '').trim();
      if (!tagLabel) return;
      const tag = state.repairOrderTags.find((item) => item.label === tagLabel);
      if (!tag) return;
      state.repairOrderTagColor = normalizeTagColor(tag.color);
      state.repairOrderTags = state.repairOrderTags.filter((item) => item.label !== tagLabel);
      if (els.repairOrderTagInput) {
        els.repairOrderTagInput.value = tag.label;
        els.repairOrderTagInput.focus();
      }
      renderRepairOrderTags();
      scheduleRepairOrderSaveDirtyStateSync();
    }

    function removeRepairOrderTag(label) {
      state.repairOrderTags = state.repairOrderTags.filter((tag) => tag.label !== String(label || '').trim());
      renderRepairOrderTags();
      scheduleRepairOrderSaveDirtyStateSync();
    }

    function handleRepairOrderTagInputKeydown(event) {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      addRepairOrderTag();
    }

    const ATTACHMENT_ALLOWED_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.pdf']);
    const ATTACHMENT_PREVIEWABLE_EXTENSIONS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif']);
    const ATTACHMENT_ALLOWED_LABEL = 'PNG, JPG, JPEG, WEBP, GIF, DOC, DOCX, XLS, XLSX, TXT, PDF';
    const ATTACHMENT_MAX_SIZE_BYTES = 15 * 1024 * 1024;
    const SHARED_FILE_UPLOAD_MAX_SIZE_BYTES = 25 * 1024 * 1024;
    const ATTACHMENT_EXTENSION_TO_MIME = {
      '.png': 'image/png',
      '.jpg': 'image/jpeg',
      '.jpeg': 'image/jpeg',
      '.webp': 'image/webp',
      '.gif': 'image/gif',
      '.doc': 'application/msword',
      '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      '.xls': 'application/vnd.ms-excel',
      '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      '.txt': 'text/plain',
      '.pdf': 'application/pdf',
    };
    const ATTACHMENT_EXTENSION_TO_ALLOWED_MIMES = {
      '.png': ['image/png'],
      '.jpg': ['image/jpeg', 'image/jpg', 'image/pjpeg'],
      '.jpeg': ['image/jpeg', 'image/jpg', 'image/pjpeg'],
      '.webp': ['image/webp'],
      '.gif': ['image/gif'],
      '.doc': ['application/msword'],
      '.docx': ['application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/zip'],
      '.xls': ['application/vnd.ms-excel'],
      '.xlsx': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/zip'],
      '.txt': ['text/plain'],
      '.pdf': ['application/pdf'],
    };
    const ATTACHMENT_MIME_TO_EXTENSION = {
      'image/png': '.png',
      'image/jpeg': '.jpg',
      'image/jpg': '.jpg',
      'image/pjpeg': '.jpg',
      'image/webp': '.webp',
      'image/gif': '.gif',
      'application/msword': '.doc',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
      'application/vnd.ms-excel': '.xls',
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': '.xlsx',
      'text/plain': '.txt',
      'application/pdf': '.pdf',
    };

    function arrayBufferToBase64(buffer) {
      const bytes = new Uint8Array(buffer);
      const chunkSize = 0x8000;
      let binary = '';
      for (let index = 0; index < bytes.length; index += chunkSize) {
        const chunk = bytes.subarray(index, index + chunkSize);
        binary += String.fromCharCode.apply(null, chunk);
      }
      return btoa(binary);
    }

    function attachmentStamp() {
      const stamp = new Date().toISOString().replace(/[.]\d+Z$/, 'Z').replace(/[:T]/g, '-');
      return stamp;
    }

    function clipboardAttachmentName(prefix, extension) {
      return prefix + '-' + attachmentStamp() + extension;
    }

    function clipboardTextAttachmentName() {
      return clipboardAttachmentName('clipboard', '.txt');
    }

    function normalizeAttachmentMimeType(mimeType) {
      return String(mimeType || '').split(';', 1)[0].trim().toLowerCase();
    }

    function attachmentExtension(fileName) {
      const normalizedName = String(fileName || '').trim();
      const dotIndex = normalizedName.lastIndexOf('.');
      if (dotIndex < 0) return '';
      return normalizedName.slice(dotIndex).toLowerCase();
    }

    function attachmentMimeTypeFromExtension(extension) {
      return ATTACHMENT_EXTENSION_TO_MIME[String(extension || '').toLowerCase()] || '';
    }

    function attachmentValidationMessage() {
      return 'РАЗРЕШЕНЫ ТОЛЬКО ' + ATTACHMENT_ALLOWED_LABEL + '.';
    }

    function normalizeUploadableAttachmentFile(file) {
      if (!(file instanceof File)) {
        throw new Error('НЕ УДАЛОСЬ ПРОЧИТАТЬ ФАЙЛ ДЛЯ ЗАГРУЗКИ.');
      }
      const normalizedMime = normalizeAttachmentMimeType(file.type);
      let fileName = String(file.name || '').trim();
      let extension = attachmentExtension(fileName);
      if (!fileName && ATTACHMENT_MIME_TO_EXTENSION[normalizedMime]) {
        const prefix = normalizedMime.startsWith('image/') ? 'clipboard-image' : 'attachment';
        fileName = clipboardAttachmentName(prefix, ATTACHMENT_MIME_TO_EXTENSION[normalizedMime]);
        extension = attachmentExtension(fileName);
      }
      if (!fileName) {
        throw new Error('НЕ УДАЛОСЬ ОПРЕДЕЛИТЬ ИМЯ ФАЙЛА ДЛЯ ЗАГРУЗКИ.');
      }
      if (!extension && ATTACHMENT_MIME_TO_EXTENSION[normalizedMime]) {
        fileName += ATTACHMENT_MIME_TO_EXTENSION[normalizedMime];
        extension = attachmentExtension(fileName);
      }
      if (!extension || !ATTACHMENT_ALLOWED_EXTENSIONS.has(extension)) {
        throw new Error(attachmentValidationMessage());
      }
      if (file.size > ATTACHMENT_MAX_SIZE_BYTES) {
        throw new Error('ФАЙЛ СЛИШКОМ БОЛЬШОЙ. ЛИМИТ 15 МБ.');
      }
      const allowedMimeTypes = ATTACHMENT_EXTENSION_TO_ALLOWED_MIMES[extension] || [];
      if (normalizedMime && normalizedMime !== 'application/octet-stream' && !allowedMimeTypes.includes(normalizedMime)) {
        throw new Error('MIME-ТИП ФАЙЛА НЕ СООТВЕТСТВУЕТ ЕГО РАСШИРЕНИЮ.');
      }
      const finalMimeType = normalizedMime || attachmentMimeTypeFromExtension(extension) || 'application/octet-stream';
      if (fileName === file.name && finalMimeType === (file.type || '')) {
        return file;
      }
      return new File([file], fileName, { type: finalMimeType, lastModified: file.lastModified || Date.now() });
    }

    function filesFromTransfer(transfer, { includeText = false } = {}) {
      const direct = Array.from(transfer?.files || []).filter(Boolean);
      if (direct.length) return direct;
      const items = Array.from(transfer?.items || []).filter((item) => item.kind === 'file');
      if (items.length) return items.map((item) => item.getAsFile?.()).filter(Boolean);
      // A file description is not a substitute for an unreadable file.
      if (!includeText || Array.from(transfer?.types || []).includes('Files')) return [];
      const text = transfer?.getData?.('text/plain') || '';
      if (!text.trim()) return [];
      return [new File([text], clipboardTextAttachmentName(), { type: 'text/plain' })];
    }

    function vehicleInputId(fieldName) {
      return 'vehicleField_' + fieldName;
    }

    function emptyVehicleProfile() {
      const profile = {
        manual_fields: [],
        autofilled_fields: [],
        tentative_fields: [],
        field_sources: {},
        customer_phones: [],
        raw_input_text: '',
        raw_image_text: '',
        image_parse_status: 'not_attempted',
        warnings: [],
      };
      VEHICLE_PRIMARY_FIELDS.forEach((fieldName) => {
        profile[fieldName] = VEHICLE_FIELD_MAP[fieldName]?.type === 'number' ? null : '';
      });
      return profile;
    }

    function cloneVehicleProfile(profile) {
      const cloned = emptyVehicleProfile();
      if (profile && typeof profile === 'object') {
        const raw = JSON.parse(JSON.stringify(profile));
        Object.assign(cloned, raw);
      }
      cloned.source_links_or_refs = Array.isArray(cloned.source_links_or_refs) ? cloned.source_links_or_refs : [];
      cloned.customer_phones = normalizePhoneList([cloned.customer_phone, ...(Array.isArray(cloned.customer_phones) ? cloned.customer_phones : [])]);
      cloned.customer_phone = cloned.customer_phones[0] || String(cloned.customer_phone || '').trim();
      cloned.manual_fields = Array.isArray(cloned.manual_fields) ? Array.from(new Set(cloned.manual_fields)) : [];
      cloned.autofilled_fields = Array.isArray(cloned.autofilled_fields) ? Array.from(new Set(cloned.autofilled_fields)) : [];
      cloned.tentative_fields = Array.isArray(cloned.tentative_fields) ? Array.from(new Set(cloned.tentative_fields)) : [];
      cloned.field_sources = cloned.field_sources && typeof cloned.field_sources === 'object' ? cloned.field_sources : {};
      cloned.warnings = Array.isArray(cloned.warnings) ? cloned.warnings : [];
      if (!String(cloned.registration_plate || '').trim() && String(cloned.license_plate || '').trim()) {
        cloned.registration_plate = cloned.license_plate;
      }
      return cloned;
    }

    function normalizeVehicleNumber(rawValue, { integer = false } = {}) {
      const value = String(rawValue ?? '').trim().replace(',', '.');
      if (!value) return null;
      if (integer && !/^-?\d+$/.test(value)) return null;
      if (integer && value.replace(/^-/, '').length > 12) return null;
      if (!integer && value.replace(/^-/, '').length > 24) return null;
      const parsed = integer ? Number.parseInt(value, 10) : Number.parseFloat(value);
      return Number.isFinite(parsed) ? parsed : null;
    }

    function cardVehicleNumbersCanSave(mobile = false) {
      for (const [name, label] of [['production_year', 'ГОД'], ['mileage', 'ПРОБЕГ']]) {
        const input = mobile ? document.getElementById(name === 'mileage' ? 'mobileCardVehicleMileage' : 'mobileCardVehicleYear') : getVehicleFieldInput(name);
        if (!input) continue;
        const value = input.value;
        const invalid = input.validity.badInput || (value && (!/^-?\d{1,12}$/.test(value)
          || Number(value) > 1000000000 || (name === 'mileage' ? Number(value) < 0 : Number(value) <= 0)));
        if (!invalid) continue;
        setStatus(label + ': УКАЖИТЕ ЦЕЛОЕ ЧИСЛО ОТ 1 ДО 1000000000 ИЛИ ОСТАВЬТЕ ПОЛЕ ПУСТЫМ.', true);
        input.focus();
        return false;
      }
      return true;
    }

    function cardVehicleTextCanSave(mobile = false) {
      const fields = [
        ['customer_name', 'ФИО КЛИЕНТА'], ['registration_plate', 'ГОС НОМЕР'],
        ['engine_model', 'МОДЕЛЬ ДВИГАТЕЛЯ'], ['gearbox_model', 'МОДЕЛЬ КПП'], ['drivetrain', 'ПРИВОД'],
      ].map(([name, label]) => [mobile
        ? els.mobileCardVehicleProfile?.querySelector('[data-mobile-vehicle-field="' + name + '"]')
        : getVehicleFieldInput(name), label, null, 120]);
      return repairOrderTextWithinLimits(fields, (field) => {
        if (mobile) setMobileCardTab('vehicle');
        field.focus({ preventScroll: true });
      });
    }

    function cardMileageCanSave(profile) {
      if (profile?.mileage !== 0) return true;
      setStatus('НУЛЕВОЙ ПРОБЕГ НЕ СОХРАНЯЕТСЯ. УКАЖИТЕ ПОЛОЖИТЕЛЬНОЕ ЗНАЧЕНИЕ ИЛИ ОСТАВЬТЕ ПОЛЕ ПУСТЫМ.', true);
      return false;
    }

    function normalizeVehicleLinksInput(rawValue) {
      if (Array.isArray(rawValue)) return rawValue.map((item) => String(item || '').trim()).filter(Boolean);
      return String(rawValue || '')
        .split(/[\n,]/)
        .map((item) => item.trim())
        .filter(Boolean);
    }

    function vehicleDisplayFromProfile(profile) {
      const displayName = String(profile?.display_name || '').trim();
      if (displayName) return profile?.production_year ? (displayName + ' ' + profile.production_year) : displayName;
      const parts = [profile?.make_display, profile?.model_display].filter(Boolean);
      if (!parts.length) return '';
      const base = parts.join(' ');
      return profile?.production_year ? (base + ' ' + profile.production_year) : base;
    }

    function vehicleDisplayNameInputValue(profile) {
      const displayName = String(profile?.display_name || '').trim();
      if (!displayName) return '';
      const displayParts = splitVehicleDisplayName(displayName, profile?.production_year);
      return [displayParts.make_display, displayParts.model_display].filter(Boolean).join(' ').trim() || displayName;
    }

    function splitVehicleDisplayName(value, productionYear = null) {
      let text = String(value || '').trim().replace(/\s+/g, ' ');
      const year = finiteNumber(productionYear);
      const yearSuffix = ' ' + year;
      if (year && text.endsWith(yearSuffix)) text = text.slice(0, -yearSuffix.length).trim();
      if (!text) return { make_display: '', model_display: '' };
      const parts = text.split(/\s+/, 2);
      return {
        make_display: parts[0] || '',
        model_display: text.slice((parts[0] || '').length).trim(),
      };
    }

    function vinLooksSuspicious(value) {
      const normalized = String(value || '').toUpperCase().replace(/\s+/g, '');
      if (!normalized) return false;
      if (normalized.length !== 17) return true;
      if (/[IOQ]/.test(normalized)) return true;
      return !/^[A-HJ-NPR-Z0-9]{17}$/.test(normalized);
    }

    function vehicleFieldControlHtml(field) {
      const inputId = vehicleInputId(field.name);
      if (field.name === 'customer_phone') {
        return '<div class="vehicle-phone-list" id="vehicleCustomerPhoneFields"></div>';
      }
      if (field.kind === 'textarea') {
        return '<textarea id="' + inputId + '" data-vehicle-field-input="' + field.name + '" placeholder="' + escapeHtml(field.placeholder || '') + '"></textarea>';
      }
      if (field.kind === 'select') {
        return '<select id="' + inputId + '" data-vehicle-field-input="' + field.name + '">' +
          (field.options || []).map((option) => '<option value="' + escapeHtml(option.value) + '">' + escapeHtml(option.label) + '</option>').join('') +
          '</select>';
      }
      const attrs = [
        'id="' + inputId + '"',
        'data-vehicle-field-input="' + field.name + '"',
        'type="' + escapeHtml(field.type || 'text') + '"',
        field.placeholder ? 'placeholder="' + escapeHtml(field.placeholder) + '"' : '',
        field.min ? 'min="' + escapeHtml(field.min) + '"' : '',
        field.max ? 'max="' + escapeHtml(field.max) + '"' : '',
        field.step ? 'step="' + escapeHtml(field.step) + '"' : '',
        field.maxlength ? 'maxlength="' + escapeHtml(field.maxlength) + '"' : '',
        field.mono ? 'class="vehicle-control--mono"' : '',
        (field.name === 'customer_name' || field.name === 'customer_phone') ? 'autocomplete="new-password" autocapitalize="off" autocorrect="off" spellcheck="false"' : '',
      ].filter(Boolean).join(' ');
      const inputHtml = '<input ' + attrs + '>';
      if (field.name === 'customer_name') {
        return '<div class="vehicle-client-row">' +
          inputHtml +
          '<button class="vehicle-client-create" type="button" data-open-card-client-create="true" aria-label="Создать клиента из карточки" title="Создать клиента">+</button>' +
          '</div>';
      }
      return inputHtml;
    }

    function renderVehicleProfileFields() {
      els.vehicleProfileFields.innerHTML = VEHICLE_FIELD_GROUPS.map((group, index) => {
        const fields = group.fields.map((field) => {
          const copyButton = field.copy
            ? '<button class="vehicle-copy" type="button" data-copy-vehicle-field="' + escapeHtml(field.name) + '" data-copy-available="false" title="Нет данных для копирования" disabled>копия</button>'
            : '';
          return '<div class="field field--compact vehicle-field' + (field.wide ? ' vehicle-field--wide' : '') + (field.centered ? ' vehicle-field--centered' : '') + '">' +
            '<div class="vehicle-field__label"><span>' + escapeHtml(field.label) + '</span>' + copyButton + '</div>' +
            vehicleFieldControlHtml(field) +
            '</div>';
        }).join('');
        return '<section class="vehicle-group' + (index === 0 ? ' vehicle-group--identity' : '') + (index === 1 ? ' vehicle-group--aggregates' : '') + '">' +
          (group.title ? '<div class="vehicle-group__title">' + escapeHtml(group.title) + '</div>' : '') +
          '<div class="vehicle-group__grid">' + fields + '</div>' +
          '</section>';
      }).join('');
      els.vehicleProfileFields.querySelectorAll('[data-vehicle-field-input]').forEach((input) => {
        input.addEventListener('input', () => handleVehicleFieldInput(input.dataset.vehicleFieldInput));
        input.addEventListener('change', () => handleVehicleFieldInput(input.dataset.vehicleFieldInput));
        if (input.dataset.vehicleFieldInput === 'customer_name' || input.dataset.vehicleFieldInput === 'customer_phone') {
          input.addEventListener('keydown', handleClientSuggestionKeydown);
        }
      });
      syncVehicleCopyButtons();
    }

    function renderVehicleCustomerPhoneFields(values = ['']) {
      const container = document.getElementById('vehicleCustomerPhoneFields');
      if (!container) return;
      const visible = normalizePhoneList(values, { preserveEmpty: true });
      if (!visible.length) visible.push('');
      container.innerHTML = visible.map((phone, index) => {
        const inputId = index === 0 ? vehicleInputId('customer_phone') : vehicleInputId('customer_phone_' + (index + 1));
        const actionButton = index === 0
          ? '<button class="btn btn--ghost vehicle-phone-add" type="button" data-vehicle-phone-add="true" title="Добавить телефон"' + (visible.length >= CLIENT_PHONE_LIMIT ? ' disabled' : '') + '>+</button>'
          : '<button class="btn btn--ghost vehicle-phone-remove" type="button" data-vehicle-phone-remove="' + index + '" title="Удалить телефон">×</button>';
        return '<div class="vehicle-phone-row">'
          + '<input id="' + inputId + '" data-vehicle-field-input="customer_phone" data-vehicle-phone-input="' + index + '" type="text" maxlength="80" autocomplete="new-password" autocapitalize="off" autocorrect="off" spellcheck="false" value="' + escapeHtml(phone) + '">'
          + actionButton
          + '</div>';
      }).join('');
      container.querySelectorAll('[data-vehicle-phone-input]').forEach((input) => {
        input.addEventListener('input', () => handleVehicleFieldInput('customer_phone'));
        input.addEventListener('change', () => handleVehicleFieldInput('customer_phone'));
        input.addEventListener('keydown', handleClientSuggestionKeydown);
      });
    }

    function readVehicleCustomerPhoneFields() {
      const inputs = Array.from(document.querySelectorAll('#vehicleCustomerPhoneFields [data-vehicle-phone-input]'));
      return normalizePhoneList(inputs.map((input) => input.value));
    }

    function addVehicleCustomerPhoneField() {
      const container = document.getElementById('vehicleCustomerPhoneFields');
      if (!container) return;
      const inputs = Array.from(container.querySelectorAll('[data-vehicle-phone-input]'));
      const values = inputs.map((input) => input.value);
      if (values.length >= CLIENT_PHONE_LIMIT) return;
      values.push('');
      renderVehicleCustomerPhoneFields(values);
      const input = document.getElementById(vehicleInputId('customer_phone_' + values.length));
      if (input instanceof HTMLInputElement) input.focus();
      handleVehicleFieldInput('customer_phone');
    }

    function removeVehicleCustomerPhoneField(index) {
      const normalizedIndex = finiteNumber(index, NaN);
      if (!Number.isInteger(normalizedIndex) || normalizedIndex <= 0) return;
      const inputs = Array.from(document.querySelectorAll('#vehicleCustomerPhoneFields [data-vehicle-phone-input]'));
      const values = inputs.map((input) => input.value);
      values.splice(normalizedIndex, 1);
      renderVehicleCustomerPhoneFields(values.length ? values : ['']);
      handleVehicleFieldInput('customer_phone');
    }

    function getVehicleFieldInput(fieldName) {
      return document.getElementById(vehicleInputId(fieldName));
    }

    function setVehicleFieldValue(fieldName, value) {
      if (fieldName === 'customer_phone') {
        renderVehicleCustomerPhoneFields(value);
        return;
      }
      const input = getVehicleFieldInput(fieldName);
      if (!input) return;
      if (Array.isArray(value)) {
        input.value = value.join('\n');
        return;
      }
      input.value = value === null || value === undefined ? '' : String(value);
    }

    function readVehicleFieldValue(fieldName) {
      if (fieldName === 'customer_phone') return readVehicleCustomerPhoneFields()[0] || '';
      const input = getVehicleFieldInput(fieldName);
      const field = VEHICLE_FIELD_MAP[fieldName] || {};
      if (!input) return field.type === 'number' ? null : '';
      if (field.kind === 'textarea' && fieldName === 'source_links_or_refs') return normalizeVehicleLinksInput(input.value);
      if (field.kind === 'select') return String(input.value || '').trim();
      if (field.type === 'number') return normalizeVehicleNumber(input.value, { integer: field.step === '1' });
      return String(input.value || '').trim();
    }

    function syncVehicleCopyButtons() {
      document.querySelectorAll('[data-copy-vehicle-field]').forEach((button) => {
        const rawValue = readVehicleFieldValue(button.dataset.copyVehicleField);
        const value = Array.isArray(rawValue) ? rawValue.join('\n').trim() : String(rawValue || '').trim();
        button.disabled = !value;
        button.dataset.copyAvailable = value ? 'true' : 'false';
        button.title = value ? 'Скопировать поле' : 'Нет данных для копирования';
      });
    }

    function applyVehicleProfileToForm(profile) {
      const normalized = cloneVehicleProfile(profile);
      if (!String(normalized.display_name || '').trim()) {
        normalized.display_name = vehicleDisplayFromProfile(normalized);
      }
      normalized.display_name = vehicleDisplayNameInputValue(normalized);
      state.vehicleProfileDraft = normalized;
      VEHICLE_PRIMARY_FIELDS.forEach((fieldName) => setVehicleFieldValue(fieldName, normalized[fieldName]));
      renderVehicleCustomerPhoneFields(normalized.customer_phones.length ? normalized.customer_phones : [normalized.customer_phone]);
      syncVehicleCopyButtons();
      refreshVehiclePanel();
    }

    function handleVehicleFieldInput(fieldName) {
      if (!fieldName) return;
      const profile = cloneVehicleProfile(state.vehicleProfileDraft || emptyVehicleProfile());
      profile[fieldName] = readVehicleFieldValue(fieldName);
      if (fieldName === 'customer_phone') {
        profile.customer_phones = readVehicleCustomerPhoneFields();
        profile.customer_phone = profile.customer_phones[0] || '';
      }
      const manualFields = new Set(profile.manual_fields || []);
      const autofilledFields = new Set(profile.autofilled_fields || []);
      const tentativeFields = new Set(profile.tentative_fields || []);
      manualFields.add(fieldName);
      autofilledFields.delete(fieldName);
      tentativeFields.delete(fieldName);
      if (fieldName !== 'source_links_or_refs') profile.field_sources[fieldName] = 'manual_ui';
      profile.manual_fields = Array.from(manualFields).sort();
      profile.autofilled_fields = Array.from(autofilledFields).sort();
      profile.tentative_fields = Array.from(tentativeFields).sort();
      state.vehicleProfileDraft = profile;
      syncVehicleCopyButtons();
      refreshVehiclePanel();
      if (['customer_name', 'customer_phone', 'vin', 'registration_plate', 'body_number'].includes(fieldName)) {
        if (!state.editingId) {
          state.pendingCardClientId = '';
          state.pendingCardClientVehicleId = '';
          state.pendingCreateClientVehicleFromCard = false;
        }
        scheduleClientSuggestionsForCard();
      } else if (['display_name', 'make_display', 'model_display', 'production_year', 'chassis_number'].includes(fieldName)
          && state.clientSuggestionSignature !== null
          && state.clientSuggestionSignature !== clientSuggestionContextSignature(readVehicleProfileForm())) {
        // Update a pending lookup without starting one for vehicle fields alone.
        if (state.clientSuggestTimer || state.clientSuggestionRequests.size) scheduleClientSuggestionsForCard();
        else hideClientSuggestions();
      }
    }

    function readVehicleProfileForm() {
      const profile = cloneVehicleProfile(state.vehicleProfileDraft || emptyVehicleProfile());
      VEHICLE_PRIMARY_FIELDS.forEach((fieldName) => {
        profile[fieldName] = readVehicleFieldValue(fieldName);
      });
      profile.customer_phones = readVehicleCustomerPhoneFields();
      profile.customer_phone = profile.customer_phones[0] || '';
      const displayName = String(profile.display_name || '').trim();
      const baseProfile = state.editingId && state.activeCard?.id === state.editingId ? state.activeCard.vehicle_profile : null;
      const unchangedDisplayName = baseProfile && displayName === vehicleDisplayNameInputValue(baseProfile);
      const selectedName = !state.editingId && state.vehicleSelectedNameBaseline;
      if (unchangedDisplayName) {
        profile.make_display = baseProfile.make_display;
        profile.model_display = baseProfile.model_display;
      } else if (selectedName && displayName === selectedName.name) {
        profile.make_display = selectedName.make;
        profile.model_display = selectedName.model;
      } else if (displayName) {
        const displayParts = splitVehicleDisplayName(displayName, profile.production_year);
        profile.make_display = displayParts.make_display;
        profile.model_display = displayParts.model_display;
        const manualFields = new Set(profile.manual_fields || []);
        const fieldSources = profile.field_sources && typeof profile.field_sources === 'object' ? profile.field_sources : {};
        if (manualFields.has('display_name')) {
          manualFields.add('make_display');
          manualFields.add('model_display');
          fieldSources.make_display = fieldSources.display_name || 'manual_ui';
          fieldSources.model_display = fieldSources.display_name || 'manual_ui';
          profile.manual_fields = Array.from(manualFields).sort();
          profile.field_sources = fieldSources;
        }
      }
      // Keep the first create payload consistent with the confirmed empty identity.
      if (profile.make_display == null) profile.make_display = '';
      if (profile.model_display == null) profile.model_display = '';
      const warnings = Array.isArray(profile.warnings) ? profile.warnings.filter((item) => item !== 'VIN требует ручной проверки.') : [];
      if (vinLooksSuspicious(profile.vin)) warnings.push('VIN требует ручной проверки.');
      profile.warnings = warnings;
      state.vehicleProfileDraft = cloneVehicleProfile(profile);
      return profile;
    }

    function renderCardClientCreatePhoneFields(values = ['']) {
      const container = els.cardClientCreatePhoneFields || document.getElementById('cardClientCreatePhoneFields');
      if (!container) return;
      const visible = normalizePhoneList(values, { preserveEmpty: true });
      if (!visible.length) visible.push('');
      container.innerHTML = visible.map((phone, index) => {
        const inputId = index === 0 ? 'cardClientCreatePhoneInput' : 'cardClientCreatePhoneInput' + (index + 1);
        const actionButton = index === 0
          ? '<button class="btn btn--ghost client-phone-add" type="button" data-card-client-phone-add="true" title="Добавить телефон"' + (visible.length >= CLIENT_PHONE_LIMIT ? ' disabled' : '') + '>+</button>'
          : '<button class="btn btn--ghost client-phone-remove" type="button" data-card-client-phone-remove="' + index + '" title="Удалить телефон">×</button>';
        return '<div class="client-phone-row">'
          + '<input id="' + inputId + '" data-card-client-phone-input="' + index + '" type="text" maxlength="80" autocomplete="new-password" autocapitalize="off" autocorrect="off" spellcheck="false" value="' + escapeHtml(phone) + '">'
          + actionButton
          + '</div>';
      }).join('');
    }

    function readCardClientCreatePhoneFields() {
      const inputs = Array.from(document.querySelectorAll('#cardClientCreatePhoneFields [data-card-client-phone-input]'));
      return normalizePhoneList(inputs.map((input) => input.value));
    }

    function addCardClientCreatePhoneField() {
      const current = Array.from(document.querySelectorAll('#cardClientCreatePhoneFields [data-card-client-phone-input]')).map((input) => input.value);
      if (current.length >= CLIENT_PHONE_LIMIT) return;
      const next = current.length ? current.slice() : [''];
      next.push('');
      renderCardClientCreatePhoneFields(next);
      const input = document.getElementById('cardClientCreatePhoneInput' + next.length);
      if (input instanceof HTMLInputElement) input.focus();
    }

    function removeCardClientCreatePhoneField(index) {
      const normalizedIndex = finiteNumber(index, NaN);
      if (!Number.isInteger(normalizedIndex) || normalizedIndex <= 0) return;
      const values = Array.from(document.querySelectorAll('#cardClientCreatePhoneFields [data-card-client-phone-input]')).map((input) => input.value);
      values.splice(normalizedIndex, 1);
      renderCardClientCreatePhoneFields(values.length ? values : ['']);
    }

    function cardClientCreateVehicleSummary(profile) {
      const vehicle = vehicleDisplayFromProfile(profile) || String(els.cardVehicle?.value || '').trim();
      const parts = [
        vehicle,
        profile?.registration_plate,
        profile?.vin,
      ].map((item) => String(item || '').trim()).filter(Boolean);
      return parts.join(' · ') || 'ДАННЫЕ АВТО ЕЩЁ НЕ ЗАПОЛНЕНЫ.';
    }

    function setCardClientCreateSaving(isSaving) {
      const saving = Boolean(isSaving);
      state.cardClientCreateSaving = saving;
      const fields = els.cardClientCreateModal?.querySelectorAll('input, textarea, select, button:not([data-close])') || [];
      if (saving && !state.cardClientCreateControls) {
        state.cardClientCreateControls = Array.from(fields).map((field) => [field, field.disabled]);
        fields.forEach((field) => { field.disabled = true; });
      } else if (!saving && state.cardClientCreateControls) {
        state.cardClientCreateControls.forEach(([field, disabled]) => { field.disabled = disabled; });
        state.cardClientCreateControls = null;
      }
      if (els.cardClientCreateSaveButton) {
        els.cardClientCreateSaveButton.disabled = saving;
        els.cardClientCreateSaveButton.textContent = saving ? 'СОЗДАЕМ...' : 'СОЗДАТЬ И ПРИВЯЗАТЬ';
      }
    }

    function resetCardClientCreateForm(profile = readVehicleProfileForm()) {
      const displayName = String(profile.customer_name || '').trim();
      const phones = normalizePhoneList([
        profile.customer_phone,
        ...(Array.isArray(profile.customer_phones) ? profile.customer_phones : []),
      ]);
      if (els.cardClientCreateTypeInput) els.cardClientCreateTypeInput.value = 'person';
      if (els.cardClientCreateNameInput) els.cardClientCreateNameInput.value = displayName;
      renderCardClientCreatePhoneFields(phones.length ? phones : ['']);
      if (els.cardClientCreateCommentInput) els.cardClientCreateCommentInput.value = '';
      const vehicleAvailable = profileHasVehicleIdentity(profile);
      if (els.cardClientCreateVehicleInput) {
        els.cardClientCreateVehicleInput.checked = vehicleAvailable;
        els.cardClientCreateVehicleInput.disabled = !vehicleAvailable;
      }
      if (els.cardClientCreateVehicleSummary) {
        els.cardClientCreateVehicleSummary.textContent = vehicleAvailable
          ? cardClientCreateVehicleSummary(profile)
          : 'ДАННЫЕ АВТО ЕЩЁ НЕ ЗАПОЛНЕНЫ.';
      }
      setCardClientCreateSaving(false);
    }

    function openCardClientCreateModal() {
      if (state.cardFormStale) return setStatus(els.cardSaveConflict.textContent, true);
      if (state.cardClientCreateSaving) { setStatus('ДОЖДИТЕСЬ СОЗДАНИЯ КЛИЕНТА.', true); return false; }
      state.cardClientCreateGeneration += 1;
      const profile = readVehicleProfileForm();
      resetCardClientCreateForm(profile);
      hideClientSuggestions();
      pushModal('card-client-create', els.cardClientCreateModal, { parentKey: 'card' });
      window.setTimeout(() => {
        const target = els.cardClientCreateNameInput?.value
          ? document.querySelector('#cardClientCreatePhoneFields [data-card-client-phone-input]')
          : els.cardClientCreateNameInput;
        if (target instanceof HTMLElement) target.focus({ preventScroll: true });
      }, 0);
    }

    function closeCardClientCreateModal({ completed = false } = {}) {
      if (state.cardClientCreateSaving && !completed) { setStatus('ДОЖДИТЕСЬ СОЗДАНИЯ КЛИЕНТА.', true); return false; }
      const checkpoint = state.cardClientCreateCheckpoint;
      const ownerKey = JSON.stringify([state.viewerStateGeneration, state.operatorSessionToken, state.cardEditingGeneration || 0, String(state.editingId || state.activeCard?.id || '').trim(), state.cardClientCreateGeneration]);
      if (!completed && els.cardClientCreateModal?.classList.contains('is-open') && checkpoint?.ownerKey === ownerKey
          && checkpoint.clientId && !checkpoint.uncertain && (checkpoint.linkRejected || checkpoint.receipt?.meta?.created === false) && checkpoint.effect) {
        if (!boardModuleRecords.get('card_save')?.exports?.finishCardClientCreate(checkpoint.effect)) { setStatus('НЕ УДАЛОСЬ СНЯТЬ ЗАЩИТУ СОЗДАНИЯ КЛИЕНТА.', true); return false; }
        state.cardClientCreateCheckpoint = null;
        setStatus(checkpoint.clientCreated ? 'КЛИЕНТ СОЗДАН. НАЙДИТЕ ЕГО В СПИСКЕ КЛИЕНТОВ.' : 'КЛИЕНТ НАЙДЕН. ПРОВЕРЬТЕ СПИСОК КЛИЕНТОВ.', false, '', 'client-link');
      }
      state.cardClientCreateGeneration += 1;
      setCardClientCreateSaving(false);
      popModal('card-client-create');
      return true;
    }

    function readCardClientCreatePayload() {
      const phones = readCardClientCreatePhoneFields();
      const displayName = String(els.cardClientCreateNameInput?.value || '').trim();
      const phone = phones[0] || '';
      if (!displayName && !phone) {
        setStatus('УКАЖИТЕ ИМЯ ИЛИ ТЕЛЕФОН КЛИЕНТА.', true);
        if (els.cardClientCreateNameInput instanceof HTMLInputElement) els.cardClientCreateNameInput.focus();
        return null;
      }
      const clientType = els.cardClientCreateTypeInput?.value || 'person';
      const payload = {
        client_type: clientType,
        display_name: displayName || phone,
        phone,
        phones,
        comment: String(els.cardClientCreateCommentInput?.value || '').trim(),
      };
      if (clientType !== 'person') {
        payload.short_name = payload.display_name;
        payload.legal_name = payload.display_name;
      }
      return payload;
    }

    async function saveCardClientFromPopup() {
      if (state.cardClientCreateSaving) return;
      const cardContext = captureCardEditingContext();
      const creationGeneration = state.cardClientCreateGeneration;
      const isCurrent = () => cardContext() && creationGeneration === state.cardClientCreateGeneration;
      const payload = readCardClientCreatePayload();
      if (!payload) return;
      const profile = readVehicleProfileForm();
      const createVehicleFromCard = Boolean(els.cardClientCreateVehicleInput?.checked && !els.cardClientCreateVehicleInput?.disabled);
      setCardClientCreateSaving(true);
      try {
        const created = await createClientForCard(profile, payload, { createVehicleFromCard, creationGeneration, isCurrent });
        if (!created || !isCurrent()) return;
        closeCardClientCreateModal({ completed: true });
        setStatus(state.editingId ? 'КЛИЕНТ СОЗДАН И ПРИВЯЗАН К КАРТОЧКЕ.' : 'КЛИЕНТ СОЗДАН И БУДЕТ ПРИВЯЗАН ПОСЛЕ СОХРАНЕНИЯ КАРТОЧКИ.', false);
      } catch (error) {
        if (isCurrent()) setStatus(error.message, true);
      } finally {
        if (isCurrent()) setCardClientCreateSaving(false);
      }
    }

    async function copyVehicleFieldValue(fieldName) {
      const rawValue = readVehicleFieldValue(fieldName);
      const value = Array.isArray(rawValue) ? rawValue.join('\n') : String(rawValue || '').trim();
      if (!value) {
        setStatus('НЕТ ДАННЫХ ДЛЯ КОПИРОВАНИЯ.', true);
        return;
      }
      try {
        const temp = document.createElement('textarea');
        temp.value = value;
        temp.setAttribute('readonly', 'readonly');
        temp.style.position = 'fixed';
        temp.style.left = '-1000px';
        temp.style.top = '-1000px';
        temp.style.opacity = '0';
        document.body.appendChild(temp);
        temp.focus();
        temp.select();
        temp.setSelectionRange(0, temp.value.length);
        let copied = false;
        try {
          copied = document.execCommand('copy');
        } catch (_) {
          copied = false;
        }
        temp.remove();
        if (!copied && navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(value);
          copied = true;
        }
        if (!copied) throw new Error('copy_failed');
        setStatus('СКОПИРОВАНО: ' + fieldName.toUpperCase(), false);
      } catch (_) {
        setStatus('НЕ УДАЛОСЬ СКОПИРОВАТЬ ПОЛЕ.', true);
      }
    }

    function currentCardPayload() {
      const vehicleProfile = readVehicleProfileForm();
      const column = state.editingId
        ? (state.activeCard?.column || state.snapshot?.columns?.[0]?.id || '')
        : (state.cardCreateColumnId || state.activeCard?.column || state.snapshot?.columns?.[0]?.id || '');
      const payload = {
        actor_name: state.actor,
        source: 'ui',
        expected_updated_at: state.editingId ? String(state.activeCard?.updated_at || '') : undefined,
        vehicle: els.cardVehicle.value.trim(),
        title: els.cardTitle.value.trim(),
        description: getCardDescriptionValue(),
        column,
        tags: state.draftTags.map((tag) => ({ label: tag.label, color: tag.color })),
        vehicle_profile: vehicleProfile,
      };
      if (!state.editingId && state.cardTimerState === 'running') {
        payload.deadline = deadlineInput();
      }
      return payload;
    }

    function cardDirtyComparisonPayload(payload = currentCardPayload()) {
      return {
        vehicle: payload.vehicle || '',
        title: payload.title || '',
        description: payload.description || '',
        column: payload.column || '',
        tags: Array.isArray(payload.tags) ? payload.tags : [],
        timer_state: state.editingId ? '' : state.cardTimerState,
        deadline: !state.editingId && state.cardTimerState === 'running' ? (payload.deadline || {}) : {},
        vehicle_profile: payload.vehicle_profile || {},
      };
    }

    function cardModalPayloadKey(payload = currentCardPayload()) {
      return JSON.stringify(cardDirtyComparisonPayload(payload));
    }

    function rememberCardModalCleanState(payload = currentCardPayload()) {
      state.cardInitialPayloadKey = cardModalPayloadKey(payload);
      syncCardSaveDirtyState();
    }

    function cardModalHasUnsavedChanges() {
      if (!els.cardModal?.classList.contains('is-open')) return false;
      if (state.cardSaveInFlight || state.cardDescriptionLoading) return false;
      const initialKey = String(state.cardInitialPayloadKey || '');
      return Boolean(initialKey && initialKey !== cardModalPayloadKey());
    }

    function syncCardSaveDirtyState() {
      const hasUnsavedChanges = cardModalHasUnsavedChanges();
      if (!els.saveCardButton) return;
      els.saveCardButton.classList.toggle('is-dirty', hasUnsavedChanges);
      els.saveCardButton.setAttribute(
        'aria-label',
        hasUnsavedChanges ? 'Сохранить несохраненные изменения карточки' : 'Сохранить карточку'
      );
    }

    function scheduleCardSaveDirtyStateSync() {
      requestAnimationFrame(syncCardSaveDirtyState);
    }

    function repairOrderDirtyComparisonPayload(order = readRepairOrderFromForm()) {
      const { payment_summary, ...comparison } = order;
      return comparison;
    }

    function repairOrderModalPayloadKey(order = readRepairOrderFromForm()) {
      return JSON.stringify(repairOrderDirtyComparisonPayload(order));
    }

    function rememberRepairOrderModalCleanState(order = readRepairOrderFromForm()) {
      state.repairOrderInitialPayloadKey = repairOrderModalPayloadKey(order);
      syncRepairOrderSaveDirtyState();
    }

    function repairOrderModalHasUnsavedChanges(rows) {
      if (!els.repairOrderModal?.classList.contains('is-open')) return false;
      if (state.repairOrderSaveInFlight) return false;
      const initialKey = String(state.repairOrderInitialPayloadKey || '');
      return Boolean(initialKey && initialKey !== repairOrderModalPayloadKey(readRepairOrderFromForm(rows)));
    }

    let pendingRepairOrderCheck = null;

    function syncRepairOrderSaveDirtyState(rows) {
      pendingRepairOrderCheck = null;
      const hasUnsavedChanges = repairOrderModalHasUnsavedChanges(rows);
      if (!els.repairOrderSaveButton) return;
      els.repairOrderSaveButton.classList.toggle('is-dirty', hasUnsavedChanges);
      const label = hasUnsavedChanges
        ? 'Сохранить несохраненные изменения заказ-наряда'
        : 'Сохранить заказ-наряд';
      els.repairOrderSaveButton.setAttribute('aria-label', label);
      els.repairOrderSaveButton.title = state.repairOrderConflictMessage || label;
    }

    function scheduleRepairOrderSaveDirtyStateSync(rows) {
      if (pendingRepairOrderCheck) {
        pendingRepairOrderCheck.rows = rows;
        return;
      }
      const check = { rows };
      pendingRepairOrderCheck = check;
      requestAnimationFrame(() => {
        if (pendingRepairOrderCheck === check) syncRepairOrderSaveDirtyState(check.rows);
      });
    }

    function emptyRepairOrderRow(overrides = {}) {
      return {
        name: '',
        catalog_number: '',
        quantity: '',
        cost_price: '',
        price: '',
        total: '',
        executor_id: '',
        executor_name: '',
        work_executor_id_snapshot: '',
        work_executor_name_snapshot: '',
        work_quantity_snapshot: '',
        work_price_snapshot: '',
        work_total_snapshot: '',
        salary_mode_snapshot: '',
        base_salary_snapshot: '',
        work_percent_snapshot: '',
        salary_amount: '',
        salary_accrued_at: '',
        work_salary_override_enabled: '',
        work_salary_guarantee: '',
        work_salary_percent_override: '',
        work_salary_cost_price: '',
        work_salary_note: '',
        material_executor_id_snapshot: '',
        material_executor_name_snapshot: '',
        material_quantity_snapshot: '',
        material_price_snapshot: '',
        material_cost_price_snapshot: '',
        material_percent_snapshot: '',
        material_profit: '',
        material_salary_amount: '',
        material_salary_accrued_at: '',
        ...overrides,
      };
    }

    function parsePaymentAmount(value, { rowTotal = false } = {}) {
      // Preview and POST must agree. Never turn "1e3" into "13" by dropping letters.
      const raw = String(value ?? '').trim().replace(/[\u00a0\u202f]/g, ' ');
      const text = rowTotal ? raw.replace(/^[+-]/, '') : raw;
      if (!/^(?:(?:\d+|\d{1,3}(?: \d{3})+)(?:[.,]\d{0,2})?|[.,]\d{1,2})$/.test(text)) return null;
      const [rubles, fraction = ''] = text.replace(/ /g, '').split(/[.,]/);
      const kopecks = fraction.padEnd(2, '0');
      const minor = Number(rubles + kopecks);
      if (!Number.isSafeInteger(minor) || (!rowTotal && minor === 0)) return null;
      const amount = String(Number(rubles)) + (kopecks === '00' ? '' : '.' + kopecks);
      if (rowTotal && raw.startsWith('-') && minor) return { amount: '-' + amount, minor: -minor };
      return { amount, minor };
    }

    function repairOrderParseNumber(value) {
      const raw = String(value ?? '').trim().replace(/\s+/g, '').replace(',', '.');
      // Stored decimal values may have an exponent. Stripping its marker changes the amount.
      const normalized = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)[eE][+-]?\d+$/.test(raw)
        ? raw : raw.replace(/[^0-9.-]/g, '');
      if (!normalized) return null;
      const parsed = Number(normalized);
      return Number.isFinite(parsed) ? parsed : null;
    }

    function repairOrderRoundMoney(value) {
      return Math.round(value * 100) / 100;
    }

    function repairOrderNumberToRaw(value) {
      const rounded = repairOrderRoundMoney(value);
      if (Math.abs(rounded % 1) < 0.000001) return String(Math.trunc(rounded));
      return rounded.toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
    }

    function repairOrderNormalizeNonNegativeRaw(value) {
      const parsed = repairOrderParseNumber(value);
      if (parsed === null) return '';
      return repairOrderNumberToRaw(Math.max(parsed, 0));
    }

    function repairOrderNormalizePercentRaw(value) {
      const parsed = repairOrderParseNumber(value);
      if (parsed === null) return '';
      return repairOrderNumberToRaw(Math.min(Math.max(parsed, 0), 100));
    }

    function repairOrderNormalizeBool(value) {
      if (value === true) return 'true';
      const normalized = String(value ?? '').trim().toLowerCase();
      return ['1', 'true', 'yes', 'on', 'да'].includes(normalized) ? 'true' : '';
    }

    function repairOrderFormatMoney(value) {
      const normalized = typeof value === 'number' ? value : repairOrderParseNumber(value);
      const safeValue = normalized === null ? 0 : normalized;
      const rounded = repairOrderRoundMoney(safeValue);
      return new Intl.NumberFormat('ru-RU', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(rounded).replace(/,00$/, '') + ' ₽';
    }

    function repairOrderFormatRubles(value) {
      const normalized = typeof value === 'number' ? value : repairOrderParseNumber(value);
      const safeValue = normalized === null ? 0 : normalized;
      return new Intl.NumberFormat('ru-RU', {
        minimumFractionDigits: 0,
        maximumFractionDigits: 0,
      }).format(Math.round(safeValue)) + ' ₽';
    }

    function normalizeRepairOrderPaymentMethod(value) {
      const normalized = String(value ?? '').trim().toLowerCase();
      if (['card', 'card_transfer', 'card-transfer', 'bank_card', 'на карту', 'карта', 'перевод', 'мария'].includes(normalized)) return 'card';
      if (['cashless', 'wire', 'bank', 'безнал', 'безналичный'].includes(normalized)) return 'cashless';
      return 'cash';
    }

    function repairOrderPaymentMethodFromCashboxName(value, fallback = 'cash') {
      const normalized = String(value ?? '').trim().toLowerCase();
      if (!normalized) return normalizeRepairOrderPaymentMethod(fallback);
      if (normalized.includes('безнал') || normalized.includes('cashless') || normalized.includes('wire') || normalized.includes('bank')) {
        return 'cashless';
      }
      if (normalized.includes('на карту') || normalized.includes('карта') || normalized.includes('card') || normalized.includes('мария')) {
        return 'card';
      }
      return 'cash';
    }

    function repairOrderPaymentCashboxNames(bucket) {
      if (bucket === 'cash') return ['наличный', 'наличные', 'касса наличных оплат'];
      if (bucket === 'card') return ['на карту', 'карта', 'карта мария'];
      if (bucket === 'cashless') return ['безналичный', 'безналичная касса', 'безнал'];
      return [];
    }

    function repairOrderPaymentCashboxBucket(name) {
      const normalized = String(name ?? '').trim().toLowerCase();
      return ['cashless', 'card', 'cash'].find((bucket) =>
        repairOrderPaymentCashboxNames(bucket).includes(normalized)
      ) || '';
    }

    function repairOrderPaymentCashboxLabel(bucket, name = '') {
      const method = bucket === 'cashless' ? 'Безналичные' : (bucket === 'card' ? 'На карту' : 'Наличные');
      return String(name || '').trim() ? method + ' · ' + String(name).trim() : method;
    }

    function repairOrderPaymentCashboxItems() {
      const items = (Array.isArray(state.cashboxes) ? state.cashboxes : [])
        .slice()
        .sort((a, b) => String(a?.name || '').localeCompare(String(b?.name || ''), 'ru'));
      const buckets = ['cash', 'cashless', 'card'];
      const preferredItems = [];
      const usedIds = new Set();
      for (const bucket of buckets) {
        const candidates = repairOrderPaymentCashboxNames(bucket)
          .map((name) => items.find((item) => String(item?.name || '').trim().toLowerCase() === name))
          .filter(Boolean);
        const match = candidates.find((item) => {
          const itemId = String(item?.id || '').trim();
          if (!itemId || usedIds.has(itemId)) return false;
          return repairOrderPaymentCashboxBucket(item?.name || '') === bucket;
        });
        if (match) {
          const matchId = String(match?.id || '').trim();
          if (matchId && !usedIds.has(matchId)) {
            preferredItems.push(match);
            usedIds.add(matchId);
          }
        }
      }
      return preferredItems;
    }

    function selectedRepairOrderPaymentCashbox() {
      const cashboxId = String(els.repairOrderPaymentCashbox?.value || '').trim();
      if (!cashboxId) return null;
      return (Array.isArray(state.cashboxes) ? state.cashboxes : []).find((item) => String(item?.id || '').trim() === cashboxId) || null;
    }

    function repairOrderPaymentMethodFromPayments(payments, fallback = 'cash') {
      const normalizedPayments = Array.isArray(payments) ? payments : [];
      if (!normalizedPayments.length) return normalizeRepairOrderPaymentMethod(fallback);
      let hasCardPayment = false;
      for (const item of normalizedPayments) {
        const resolved = repairOrderPaymentMethodFromCashboxName(
          item?.cashbox_name || '',
          item?.payment_method || fallback
        );
        if (resolved === 'cashless') return 'cashless';
        if (resolved === 'card') hasCardPayment = true;
      }
      return hasCardPayment ? 'card' : normalizeRepairOrderPaymentMethod(fallback);
    }

    function normalizeRepairOrderPayment(payment, fallbackId = '') {
      const source = payment && typeof payment === 'object' ? payment : {};
      const transactionId = String(source.cash_transaction_id ?? source.cashTransactionId ?? '').trim();
      // The server compares the original amount text when deciding whether to keep the cash entry.
      const amount = String(source.amount ?? source.value ?? '').trim();
      const amountValue = transactionId ? null : repairOrderParseNumber(amount);
      return {
        id: String(source.id ?? fallbackId ?? '').trim() || fallbackId || ('payment-' + Date.now()),
        amount: amountValue === null ? amount : repairOrderNumberToRaw(amountValue),
        paid_at: String(source.paid_at ?? source.paidAt ?? source.date ?? '').trim(),
        note: String(source.note ?? source.comment ?? source.description ?? '').trim(),
        payment_method: repairOrderPaymentMethodFromCashboxName(
          source.cashbox_name ?? source.cashboxName ?? '',
          source.payment_method ?? source.paymentMethod ?? 'cash'
        ),
        actor_name: String(source.actor_name ?? source.actorName ?? '').trim(),
        cashbox_id: String(source.cashbox_id ?? source.cashboxId ?? '').trim(),
        cashbox_name: String(source.cashbox_name ?? source.cashboxName ?? '').trim(),
        cash_transaction_id: transactionId,
      };
    }

    function normalizeRepairOrderPayments(payments, legacyPrepayment = '', defaultPaidAt = '') {
      const normalizedItems = Array.isArray(payments)
        ? payments.map((item, index) => normalizeRepairOrderPayment(item, 'payment-' + (index + 1))).filter((item) => item.amount || item.note || item.paid_at)
        : [];
      if (normalizedItems.length) return normalizedItems;
      const legacyAmount = repairOrderParseNumber(legacyPrepayment);
      if (legacyAmount === null || legacyAmount === 0) return [];
      return [
        normalizeRepairOrderPayment(
          {
            id: 'legacy-prepayment',
            amount: repairOrderNumberToRaw(legacyAmount),
            paid_at: defaultPaidAt || currentRepairOrderDateTime(),
            note: 'Перенесено из предоплаты',
            payment_method: 'cash',
          },
          'legacy-prepayment'
        ),
      ];
    }

    function repairOrderPaymentsForSave(payments, savedOrder) {
      const correctionActive = Boolean(savedOrder?.correction_active
        || Object.keys(savedOrder?.active_correction || {}).length);
      if (!correctionActive) return payments;
      const previousPayments = Array.isArray(savedOrder?.payments) ? savedOrder.payments : [];
      return payments.map((payment, index) => {
        const previous = previousPayments[index];
        return previous && String(previous.id || '').trim() === String(payment.id || '').trim()
          ? { ...previous }
          : payment;
      });
    }

    function repairOrderPaymentPrefixUnchanged(previousPayments, nextPayments) {
      if (!Array.isArray(nextPayments)) return false;
      const fields = ['id', 'amount', 'paid_at', 'note', 'payment_method', 'actor_name', 'cashbox_id', 'cashbox_name', 'cash_transaction_id'];
      return previousPayments.every((previous, index) => {
        const next = nextPayments[index];
        return next && fields.every((field) => String(previous?.[field] ?? '') === String(next?.[field] ?? ''));
      });
    }

    function repairOrderExactMoney(value) {
      const match = String(value ?? '').trim().match(/^(\d+)(?:[.,](\d{1,2}))?$/);
      return match ? match[1].replace(/^0+(?=\d)/, '') + (match[2] || '').padEnd(2, '0') : null;
    }

    function repairOrderNewPaymentRecorded(payments, expected) {
      const amount = repairOrderExactMoney(expected?.amount);
      if (!Array.isArray(payments) || !expected?.id || !expected.cashbox_id || amount === null) return false;
      const matches = payments.filter((item) => item?.id === expected.id);
      if (matches.length !== 1) return false;
      const [row] = matches;
      return row.cashbox_id === expected.cashbox_id && repairOrderExactMoney(row.amount) === amount
        && typeof row.cash_transaction_id === 'string' && Boolean(row.cash_transaction_id.trim())
        && payments.filter((item) => item?.cash_transaction_id === row.cash_transaction_id).length === 1;
    }

    function repairOrderPaymentsTotalValue(payments) {
      return repairOrderRoundMoney((Array.isArray(payments) ? payments : []).reduce((total, item) => {
        return total + (repairOrderParseNumber(item?.amount) ?? 0);
      }, 0));
    }

    function repairOrderPaymentsValueByMethod(payments, method) {
      return repairOrderRoundMoney((Array.isArray(payments) ? payments : []).reduce((total, item) => {
        const paymentMethod = repairOrderPaymentMethodFromCashboxName(
          item?.cashbox_name ?? item?.cashboxName ?? '',
          item?.payment_method ?? item?.paymentMethod ?? 'cash'
        );
        if (paymentMethod !== method) return total;
        return total + (repairOrderParseNumber(item?.amount) ?? 0);
      }, 0));
    }

    function repairOrderCashPaymentsValue(payments) {
      return repairOrderPaymentsValueByMethod(payments, 'cash');
    }

    function repairOrderCardPaymentsValue(payments) {
      return repairOrderPaymentsValueByMethod(payments, 'card');
    }

    function repairOrderCashlessPaymentsValue(payments) {
      return repairOrderPaymentsValueByMethod(payments, 'cashless');
    }

    function repairOrderSummaryValue(baseTotal, payments) {
      const normalizedBaseTotal = repairOrderRoundMoney(repairOrderParseNumber(baseTotal) ?? 0);
      const normalizedPayments = Array.isArray(payments) ? payments : [];
      const basePaidCash = repairOrderCashPaymentsValue(normalizedPayments);
      const basePaidCard = repairOrderCardPaymentsValue(normalizedPayments);
      const basePaidNoncash = repairOrderCashlessPaymentsValue(normalizedPayments);
      const baseRemaining = repairOrderRoundMoney(Math.max(normalizedBaseTotal - basePaidCash - basePaidCard - basePaidNoncash, 0));
      const taxesAndFees = repairOrderRowMoney(basePaidNoncash, repairOrderTaxRate('cashless'));
      const totalPaid = repairOrderRoundMoney(basePaidCash + basePaidCard + basePaidNoncash);
      const cashDue = repairOrderRoundMoney(Math.max(normalizedBaseTotal + taxesAndFees - totalPaid, 0));
      return {
        base_total: normalizedBaseTotal,
        base_paid_cash_only: basePaidCash,
        base_paid_cash: repairOrderRoundMoney(basePaidCash + basePaidCard),
        base_paid_card: basePaidCard,
        base_paid_noncash: basePaidNoncash,
        base_remaining: baseRemaining,
        cash_due: cashDue,
        noncash_due: repairOrderCashlessGrossValue(cashDue),
        taxes_and_fees: taxesAndFees,
        total_paid: totalPaid,
        grand_total: repairOrderRoundMoney(normalizedBaseTotal + taxesAndFees),
        due_total: cashDue,
      };
    }

    function repairOrderPaymentMethodLabel(value) {
      const normalized = normalizeRepairOrderPaymentMethod(value);
      if (normalized === 'cashless') return 'Безналичный';
      if (normalized === 'card') return 'На карту';
      return 'Наличный';
    }

    function repairOrderTaxRate(value) {
      return normalizeRepairOrderPaymentMethod(value) === 'cashless' ? 0.15 : 0;
    }

    function repairOrderCashlessNetRate() {
      return 1 - repairOrderTaxRate('cashless');
    }

    function repairOrderCashlessGrossValue(netAmount) {
      const normalized = repairOrderRoundMoney(repairOrderParseNumber(netAmount) ?? 0);
      const netRate = repairOrderCashlessNetRate();
      if (normalized <= 0 || netRate <= 0) return 0;
      return repairOrderRoundMoney(normalized / netRate);
    }

    function syncRepairOrderPaymentMethod(value) {
      const normalized = normalizeRepairOrderPaymentMethod(value);
      if (els.repairOrderPaymentMethod) els.repairOrderPaymentMethod.value = normalized;
      return normalized;
    }

    function syncRepairOrderPaymentMethodFromPayments() {
      return syncRepairOrderPaymentMethod(
        repairOrderPaymentMethodFromPayments(
          state.repairOrderPayments,
          els.repairOrderPaymentMethod?.value || 'cash'
        )
      );
    }

    function renderRepairOrderPaymentCashboxOptions(selectedId = '') {
      if (!els.repairOrderPaymentCashbox) return;
      const selected = String(selectedId || '').trim();
      const preferredItems = repairOrderPaymentCashboxItems();
      const options = preferredItems.map((item) => {
        const itemId = String(item?.id || '').trim();
        const isSelected = itemId && itemId === selected ? ' selected' : '';
        return '<option value="' + escapeHtml(itemId) + '"' + isSelected + '>' + escapeHtml(repairOrderPaymentCashboxLabel(repairOrderPaymentCashboxBucket(item?.name || ''), item?.name || '')) + '</option>';
      });
      els.repairOrderPaymentCashbox.innerHTML = options.join('');
      if (!selected && preferredItems.length && !els.repairOrderPaymentCashbox.value) {
        els.repairOrderPaymentCashbox.value = String(preferredItems[0]?.id || '').trim();
      }
    }

    // Salary and payment selectors may request the same list while opening.
    // Polling and full workspace loads have different cancellation and receipt rules.
    function readCashboxOptions() {
      const pending = state.cashboxOptionsRequest;
      if (pending?.isCurrent()) return pending.promise;
      const viewer = captureViewerRequestContext();
      const access = state.employeesCashboxesAccessRevision;
      const seq = state.cashboxesRequestSeq;
      const request = { isCurrent: () => viewer.isCurrent()
        && access === state.employeesCashboxesAccessRevision && seq === state.cashboxesRequestSeq };
      state.cashboxOptionsRequest = request;
      request.promise = api('/api/list_cashboxes?limit=200').then(data => {
        if (state.cashboxOptionsRequest !== request || !viewer.isCurrent()) return null;
        const referencesAfterRevocation = data?.meta?.references_only === true && !state.employeesCashboxesAccess
          && state.employeesCashboxesAccessRevision === access + 1;
        if (seq !== state.cashboxesRequestSeq && !referencesAfterRevocation) return null;
        return data;
      }).finally(() => {
        if (state.cashboxOptionsRequest === request) state.cashboxOptionsRequest = null;
      });
      return request.promise;
    }

    async function ensureRepairOrderPaymentCashboxes(context = null) {
      const isCurrent = context?.isCurrent || (() => true);
      const accessRevision = state.employeesCashboxesAccessRevision;
      if (state.cashboxesLoaded && Array.isArray(state.cashboxes) && state.cashboxes.length) {
        if (!isCurrent()) return null;
        renderRepairOrderPaymentCashboxOptions(els.repairOrderPaymentCashbox?.value || '');
        return { cashboxes: state.cashboxes };
      }
      const data = await readCashboxOptions();
      if (!data) return null;
      const referencesOnly = data?.meta?.references_only === true;
      if (!isCurrent() || (referencesOnly && state.employeesCashboxesAccess)) return null;
      // api() can revoke full access while processing this very list of permitted names.
      const currentRevision = state.employeesCashboxesAccessRevision;
      if (currentRevision !== accessRevision && !(referencesOnly && currentRevision === accessRevision + 1)) return null;
      state.cashboxes = Array.isArray(data?.cashboxes) ? data.cashboxes : [];
      state.cashboxesLoaded = true;
      state.cashboxesReferencesOnly = referencesOnly;
      renderRepairOrderPaymentCashboxOptions(els.repairOrderPaymentCashbox?.value || '');
      return data;
    }

    function repairOrderRowHasAnyData(row) {
      return ['name', 'catalog_number', 'quantity', 'cost_price', 'price', 'total'].some((fieldName) => String(row?.[fieldName] ?? '').trim());
    }

    function repairOrderRowMoney(left, right) {
      const a = repairOrderParseNumber(left);
      const b = repairOrderParseNumber(right);
      if (a === null || b === null) return null;
      if (Number.isInteger(a) && Number.isInteger(b)) return a * b;
      // Match RepairOrderRow.computed_total: multiply decimals, then round once, half away from zero.
      let product = 1n;
      let scale = 0;
      for (const value of [left, right]) {
        const raw = String(value).replace(/\s+/g, '');
        const parts = raw.length <= 40 && raw.match(/^([+-]?\d*)(?:[.,](\d*))?(?:[eE]([+-]?\d+))?$/);
        if (!parts || (!parts[2] && !/\d/.test(parts[1]))) return repairOrderRoundMoney(a * b);
        const fraction = parts[2] || '';
        product *= BigInt(parts[1] + fraction);
        scale += fraction.length - Number(parts[3] || 0);
      }
      if (scale <= 2) return repairOrderRoundMoney(a * b);
      // Two 40-character fields cannot reach half a kopeck beyond this scale.
      if (scale > 82) return 0;
      const divisor = 10n ** BigInt(scale - 2);
      const half = (product < 0n ? -divisor : divisor) / 2n;
      return Number((product + half) / divisor) / 100;
    }

    function repairOrderResolvedRowTotalValue(row) {
      const computed = repairOrderRowMoney(row?.quantity, row?.price);
      const fallback = repairOrderRowMoney(row?.total, 1);
      if (computed === null) return fallback;
      if (fallback !== null && Math.abs(fallback - computed) <= REPAIR_ORDER_ROW_TOTAL_ROUNDING_TOLERANCE) {
        return fallback;
      }
      return computed;
    }

    function repairOrderRowsTotalValue(rows) {
      const normalizedRows = Array.isArray(rows) ? rows.map(normalizeRepairOrderRow).filter(repairOrderRowHasAnyData) : [];
      return repairOrderRoundMoney(normalizedRows.reduce((subtotal, row) => {
        return subtotal + (repairOrderResolvedRowTotalValue(row) ?? 0);
      }, 0));
    }

    function normalizeRepairOrderRow(row) {
      const source = row && typeof row === 'object' ? row : {};
      const fallbackTotal = String(source.total ?? '').trim();
      const totalValue = repairOrderResolvedRowTotalValue({
        quantity: source.quantity,
        price: source.price,
        total: fallbackTotal,
      });
      return {
        id: String(source.id ?? '').trim(),
        name: String(source.name ?? '').trim(),
        catalog_number: String(source.catalog_number ?? source.part_number ?? source.catalogNumber ?? source.partNumber ?? '').trim(),
        quantity: String(source.quantity ?? '').trim(),
        cost_price: String(source.cost_price ?? source.costPrice ?? source.purchase_price ?? source.cost ?? '').trim(),
        price: String(source.price ?? '').trim(),
        total: totalValue === null ? fallbackTotal : repairOrderNumberToRaw(totalValue),
        executor_id: String(source.executor_id ?? source.employee_id ?? '').trim(),
        executor_name: String(source.executor_name ?? source.employee_name ?? '').trim(),
        work_executor_id_snapshot: String(source.work_executor_id_snapshot ?? '').trim(),
        work_executor_name_snapshot: String(source.work_executor_name_snapshot ?? '').trim(),
        work_quantity_snapshot: String(source.work_quantity_snapshot ?? '').trim(),
        work_price_snapshot: String(source.work_price_snapshot ?? '').trim(),
        work_total_snapshot: String(source.work_total_snapshot ?? '').trim(),
        salary_mode_snapshot: String(source.salary_mode_snapshot ?? '').trim(),
        base_salary_snapshot: String(source.base_salary_snapshot ?? '').trim(),
        work_percent_snapshot: String(source.work_percent_snapshot ?? '').trim(),
        salary_amount: String(source.salary_amount ?? '').trim(),
        salary_accrued_at: String(source.salary_accrued_at ?? '').trim(),
        work_salary_override_enabled: repairOrderNormalizeBool(source.work_salary_override_enabled ?? ''),
        work_salary_guarantee: repairOrderNormalizeNonNegativeRaw(source.work_salary_guarantee ?? ''),
        work_salary_percent_override: repairOrderNormalizePercentRaw(source.work_salary_percent_override ?? ''),
        work_salary_cost_price: repairOrderNormalizeNonNegativeRaw(source.work_salary_cost_price ?? ''),
        work_salary_note: String(source.work_salary_note ?? '').trim(),
        material_executor_id_snapshot: String(source.material_executor_id_snapshot ?? '').trim(),
        material_executor_name_snapshot: String(source.material_executor_name_snapshot ?? '').trim(),
        material_quantity_snapshot: String(source.material_quantity_snapshot ?? '').trim(),
        material_price_snapshot: String(source.material_price_snapshot ?? '').trim(),
        material_cost_price_snapshot: String(source.material_cost_price_snapshot ?? '').trim(),
        material_percent_snapshot: String(source.material_percent_snapshot ?? '').trim(),
        material_profit: String(source.material_profit ?? '').trim(),
        material_salary_amount: String(source.material_salary_amount ?? '').trim(),
        material_salary_accrued_at: String(source.material_salary_accrued_at ?? '').trim(),
        inventory_item_id: String(source.inventory_item_id ?? source.inventoryItemId ?? '').trim(),
        inventory_movement_id: String(source.inventory_movement_id ?? source.inventoryMovementId ?? '').trim(),
        inventory_unit: String(source.inventory_unit ?? source.inventoryUnit ?? '').trim(),
      };
    }

    function normalizeRepairOrder(order) {
      const source = order && typeof order === 'object' ? order : {};
      const normalizeRows = (rows) => Array.isArray(rows) ? rows.map(normalizeRepairOrderRow).filter(repairOrderRowHasAnyData) : [];
      const payments = normalizeRepairOrderPayments(
        source.payments ?? source.payment_history ?? [],
        source.prepayment ?? source.advance_payment ?? source.advancePayment ?? '',
        String(source.opened_at ?? source.openedAt ?? source.date ?? '').trim()
      );
      const works = normalizeRows(source.works);
      const materials = normalizeRows(source.materials);
      const paymentMethod = repairOrderPaymentMethodFromPayments(
        payments,
        source.payment_method ?? source.paymentMethod ?? 'cash'
      );
      const subtotal = repairOrderRoundMoney(
        repairOrderRowsTotalValue(works) + repairOrderRowsTotalValue(materials)
      );
      const summary = repairOrderSummaryValue(subtotal, payments);
      return {
        number: String(source.number ?? '').trim(),
        date: String(source.date ?? '').trim(),
        status: normalizeRepairOrderStatus(source.status),
        opened_at: String(source.opened_at ?? source.openedAt ?? '').trim(),
        closed_at: String(source.closed_at ?? source.closedAt ?? '').trim(),
        client: String(source.client ?? '').trim(),
        phone: String(source.phone ?? '').trim(),
        vehicle: String(source.vehicle ?? '').trim(),
        license_plate: String(source.license_plate ?? '').trim(),
        vin: String(source.vin ?? '').trim(),
        mileage: String(source.mileage ?? source.odometer ?? '').trim(),
        payment_method: paymentMethod,
        prepayment: repairOrderNumberToRaw(repairOrderPaymentsTotalValue(payments)),
        payments,
        reason: String(source.reason ?? '').trim(),
        comment: String(source.client_information ?? source.comment ?? '').trim(),
        note: String(source.note ?? source.master_comment ?? source.masterComment ?? source.internal_comment ?? source.internalComment ?? '').trim(),
        tags: normalizeRepairOrderTags(source.tags),
        works,
        materials,
        active_correction: source.active_correction && typeof source.active_correction === 'object'
          ? { ...source.active_correction }
          : {},
        correction_active: Boolean(source.correction_active || (source.active_correction && Object.keys(source.active_correction).length)),
        payment_summary: summary,
      };
    }

    function repairOrderHasAnyData(order) {
      const normalized = normalizeRepairOrder(order);
      return Boolean(
        repairOrderTextHasMeaning(normalized.number) ||
        repairOrderTextHasMeaning(normalized.date) ||
        repairOrderTextHasMeaning(normalized.opened_at) ||
        repairOrderTextHasMeaning(normalized.closed_at) ||
        repairOrderTextHasMeaning(normalized.client) ||
        repairOrderTextHasMeaning(normalized.phone) ||
        repairOrderTextHasMeaning(normalized.vehicle) ||
        repairOrderTextHasMeaning(normalized.license_plate) ||
        repairOrderTextHasMeaning(normalized.vin) ||
        repairOrderTextHasMeaning(normalized.mileage) ||
        repairOrderMoneyHasValue(normalized.prepayment) ||
        normalized.payments.length ||
        repairOrderTextHasMeaning(normalized.reason) ||
        repairOrderTextHasMeaning(normalized.comment) ||
        repairOrderTextHasMeaning(normalized.note) ||
        normalized.tags.length ||
        normalized.works.length ||
        normalized.materials.length
      );
    }

    function repairOrderTextHasMeaning(value) {
      const normalized = String(value ?? '').trim();
      return Boolean(normalized && normalized !== '-' && normalized !== '—');
    }

    function repairOrderMoneyHasValue(value) {
      const parsed = repairOrderParseNumber(value);
      return parsed !== null && Math.abs(parsed) > 0.000001;
    }

    function repairOrderIsEmptyForArchive(order) {
      if (order?.is_empty_for_archive === true) return true;
      const normalized = normalizeRepairOrder(order);
      return !normalized.works.length
        && !normalized.materials.length
        && !normalized.payments.length
        && !repairOrderMoneyHasValue(normalized.prepayment)
        && !repairOrderMoneyHasValue(order?.subtotal_total)
        && !repairOrderMoneyHasValue(order?.due_total);
    }

    function cardArchiveAvailability(card) {
      if (!card?.id || card?.archived) return false;
      if (!repairOrderHasAnyData(card?.repair_order) || repairOrderIsEmptyForArchive(card?.repair_order)) return true;
      return normalizeRepairOrderStatus(card?.repair_order?.status) === 'closed'
        && repairOrderIsFullyPaid(card?.repair_order);
    }

    function cardArchiveUnavailableTitle(card) {
      if (!card?.id || card?.archived) return '';
      if (!repairOrderHasAnyData(card?.repair_order) || repairOrderIsEmptyForArchive(card?.repair_order)) return '';
      const number = String(card?.repair_order?.number || '').trim();
      const suffix = number ? (' №' + number) : '';
      if (normalizeRepairOrderStatus(card?.repair_order?.status) !== 'closed') {
        return 'Заказ-наряд' + suffix + ' открыт. Закройте его перед архивированием.';
      }
      if (!repairOrderIsFullyPaid(card?.repair_order)) {
        return 'Заказ-наряд' + suffix + ' закрыт, но не оплачен.';
      }
      return '';
    }

    function syncCardArchiveAction(card = state.activeCard) {
      const currentCard = card || null;
      const archiveAvailable = cardArchiveAvailability(currentCard)
        && !state.archiveMutationRequest
        && !state.cardFilesMutationRequest
        && !state.cardSaveInFlight
        && !repairOrderNeedsVerification(currentCard?.id || '');
      els.archiveAction.classList.toggle('hidden', !currentCard?.id || currentCard.archived);
      els.archiveAction.disabled = !archiveAvailable;
      els.archiveAction.dataset.archiveAvailable = archiveAvailable ? 'true' : 'false';
      els.archiveAction.title = archiveAvailable ? '' : cardArchiveUnavailableTitle(currentCard);
      return archiveAvailable;
    }

    function ensureRepairOrderRows(rows) {
      const normalized = Array.isArray(rows) ? rows.map(normalizeRepairOrderRow).filter(repairOrderRowHasAnyData) : [];
      return normalized.length ? normalized : [emptyRepairOrderRow()];
    }

    function repairOrderRowsBody(section) {
      return section === 'materials' ? els.repairOrderMaterialsBody : els.repairOrderWorksBody;
    }

    function repairOrderPadDatePart(value) {
      return String(value).padStart(2, '0');
    }

    const REPAIR_ORDER_DOTTED_DATE_PATTERN = /^(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})(?:[,\s]+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?$/;

    function repairOrderCanonicalDateValue(value) {
      const normalized = String(value ?? '').trim();
      if (!normalized) return '';
      const inlineMatch = normalized.match(REPAIR_ORDER_DOTTED_DATE_PATTERN);
      if (inlineMatch) {
        const [, day, month, year, hour = '0', minute = '0', second] = inlineMatch;
        const yearValue = Number(year);
        const resolvedYear = year.length === 2 ? yearValue + (yearValue >= 69 ? 1900 : 2000) : yearValue;
        return [
          day.padStart(2, '0'),
          month.padStart(2, '0'),
          String(resolvedYear).padStart(4, '0'),
        ].join('.') + ' ' + hour.padStart(2, '0') + ':' + minute.padStart(2, '0') + (second ? ':' + second.padStart(2, '0') : '');
      }
      const parsed = new Date(normalized);
      if (Number.isNaN(parsed.getTime())) return normalized;
      return [
        repairOrderPadDatePart(parsed.getDate()),
        repairOrderPadDatePart(parsed.getMonth() + 1),
        parsed.getFullYear(),
      ].join('.') + ' ' + repairOrderPadDatePart(parsed.getHours()) + ':' + repairOrderPadDatePart(parsed.getMinutes());
    }

    function repairOrderFormDateDisplayValue(value) {
      const canonical = repairOrderCanonicalDateValue(value);
      if (!canonical) return '';
      const year = +canonical.slice(6, 10);
      return year >= 1969 && year <= 2068 ? canonical.replace(/^(\d{2}\.\d{2}\.)\d{2}(\d{2}\s+\d{2}:\d{2}(?::\d{2})?)$/, '$1$2') : canonical;
    }

    function repairOrderInputDateDisplayValue(value) {
      const text = String(value ?? '').trim();
      return /^\d{4}-/.test(text) ? text : repairOrderFormDateDisplayValue(text);
    }

    function repairOrderFormDateValue(input) {
      const text = String(input.value ?? '').trim();
      return /^\d{4}-/.test(text) ? text : repairOrderCanonicalDateValue(text);
    }

    function repairOrderIsoValid(value) {
      const match = value.match(/^(\d{4})-(\d{2})-(\d{2})(?:[Tt ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(?:Z|[+-](\d{2})(?::?(\d{2}))?)?)?$/);
      if (!match) return false;
      const [, y, m, d, h, minute, second, offsetHour, offsetMinute] = match;
      const year = Number(y), month = Number(m), day = Number(d);
      const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
      const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
      return year > 1 && year < 9999 && month >= 1 && month <= 12 && day >= 1 && day <= days[month - 1]
        && (h === undefined || (Number(h) <= 23 && Number(minute) <= 59))
        && (second === undefined || Number(second) <= 59)
        && (offsetHour === undefined || (Number(offsetHour) <= 23 && (offsetMinute === undefined || Number(offsetMinute) <= 59)));
    }

    function repairOrderIsoFieldsValid() {
      for (const input of [els.repairOrderDate, els.repairOrderOpenedAt]) {
        if (!input) continue;
        const value = String(input.value || '').trim();
        const initial = input.dataset.initialDate || '';
        if (!value || value === initial) continue;
        if (!/^\d{4}-/.test(initial) && !/^\d{1,4}(?:-|$)/.test(value)) continue;
        const hadZone = /[Tt ].*(?:[Zz]|[+-]\d{2}(?::?\d{2})?(?::\d{2}(?:\.\d+)?)?)$/.test(initial);
        const hasZone = /[Tt ].*(?:Z|[+-]\d{2}(?::?\d{2})?)$/.test(value);
        if (!hadZone && REPAIR_ORDER_DOTTED_DATE_PATTERN.test(value)) {
          const dotted = repairOrderCanonicalDateValue(value).replace(/^(\d{2})\.(\d{2})\.(\d{4}) /, '$3-$2-$1T');
          if (repairOrderIsoValid(dotted)) continue;
        }
        if (repairOrderIsoValid(value) && (!hadZone || hasZone)) continue;
        const message = 'ПРОВЕРЬТЕ ДАТУ И ВРЕМЯ.' + (hadZone ? ' СОХРАНИТЕ ЧАСОВОЙ ПОЯС.' : '');
        setStatus(message, true);
        input.setCustomValidity?.(message);
        if (els.repairOrderPaymentsModal?.classList?.contains('is-open') && els.repairOrderPaymentsMeta) {
          els.repairOrderPaymentsMeta.textContent = message + ' ВЕРНИТЕСЬ К ЗАКАЗ-НАРЯДУ.';
        } else {
          input.focus();
          input.reportValidity?.();
        }
        return false;
      }
      return true;
    }

    function currentRepairOrderDateTime(date = new Date()) {
      // The server reads these offset-free dates in the service's timezone.
      const { year, month, day, hour, minute } = businessDateParts(date);
      return day + '.' + month + '.' + year.padStart(4, '0') + ' ' + hour + ':' + minute;
    }

    function repairOrderListDateDisplayValue(value) {
      const display = businessDisplayDateTime(value);
      return display ? display.split(' ')[0] : String(value ?? '').trim();
    }

    function repairOrderStatusLabel(status) {
      const normalized = normalizeRepairOrderStatus(status);
      if (normalized === 'closed') return 'Закрыт';
      if (normalized === 'ready') return 'Готов';
      return 'Открыт';
    }

    function normalizeRepairOrderStatus(status) {
      const normalized = String(status || '').trim().toLowerCase();
      if (normalized === 'closed') return 'closed';
      if (normalized === 'ready') return 'ready';
      return 'open';
    }

    function repairOrderCloseBlockedMessage() {
      return 'Для закрытия заказ-наряда необходимо выполнить оплату.';
    }

    function repairOrderIsFullyPaid(order) {
      return normalizeRepairOrder(order).payment_summary.cash_due <= 0;
    }

    function syncRepairOrderCloseButtonState(order = null) {
      const normalized = order ? normalizeRepairOrder(order) : readRepairOrderFromForm();
      renderRepairOrderCloseButton(normalized.status, normalized.payment_summary);
    }

    function renderRepairOrderCloseButton(status, summary) {
      const verificationPending = repairOrderNeedsVerification();
      const writeBlocked = state.repairOrderLoading || state.repairOrderWriteReady === false;
      const closeAvailable = !verificationPending && !writeBlocked
        && (status === 'closed' || summary.cash_due <= 0);
      els.repairOrderCloseButton.disabled = !closeAvailable;
      els.repairOrderCloseButton.dataset.closeAvailable = closeAvailable ? 'true' : 'false';
      els.repairOrderCloseButton.title = closeAvailable
        ? ''
        : (verificationPending
          ? repairOrderVerificationMessage()
          : (writeBlocked
            ? state.repairOrderConflictMessage || 'Дождитесь актуальной версии заказ-наряда.'
            : repairOrderCloseBlockedMessage()));
    }

    function repairOrderCardDefaults(card) {
      const currentCard = card && typeof card === 'object' ? card : {};
      const profile = currentCard.vehicle_profile && typeof currentCard.vehicle_profile === 'object' ? currentCard.vehicle_profile : {};
      const createdAt = currentCard.created_at ? new Date(currentCard.created_at) : new Date();
      const openedAt = Number.isNaN(createdAt.getTime()) ? currentCard.created_at : currentRepairOrderDateTime(createdAt);
      return normalizeRepairOrder({
        date: openedAt,
        opened_at: openedAt,
        client: profile.customer_name || '',
        phone: profile.customer_phone || '',
        vehicle: currentCard.vehicle || vehicleDisplayFromProfile(profile),
        license_plate: currentCard.repair_order?.license_plate || profile.registration_plate || profile.license_plate || '',
        vin: profile.vin || currentCard.repair_order?.vin || '',
        mileage: currentCard.repair_order?.mileage || (profile.mileage ?? ''),
        payment_method: currentCard.repair_order?.payment_method || 'cash',
        prepayment: currentCard.repair_order?.prepayment || '',
        payments: currentCard.repair_order?.payments || [],
        reason: currentCard.title || '',
        comment: currentCard.repair_order?.comment || '',
        note: currentCard.repair_order?.note || '',
        tags: currentCard.repair_order?.tags || [],
      });
    }

    function repairOrderCardDraft(card, order = {}) {
      const source = order && typeof order === 'object' ? order : {};
      const defaults = repairOrderCardDefaults(card);
      const normalized = normalizeRepairOrder(source);
      const hasField = (fieldName, aliases = []) => [fieldName].concat(aliases).some((key) => Object.prototype.hasOwnProperty.call(source, key));
      const resolvedField = (fieldName, aliases = []) => hasField(fieldName, aliases) ? normalized[fieldName] : defaults[fieldName];
      return normalizeRepairOrder({
        ...normalized,
        date: resolvedField('date'),
        opened_at: resolvedField('opened_at', ['openedAt']),
        closed_at: resolvedField('closed_at', ['closedAt']),
        client: resolvedField('client'),
        phone: resolvedField('phone'),
        vehicle: resolvedField('vehicle'),
        license_plate: resolvedField('license_plate', ['licensePlate']),
        vin: resolvedField('vin'),
        mileage: resolvedField('mileage', ['odometer']),
        payment_method: resolvedField('payment_method', ['paymentMethod']),
        prepayment: resolvedField('prepayment', ['advance_payment', 'advancePayment']),
        payments: hasField('payments', ['payment_history']) ? normalized.payments : defaults.payments,
        reason: resolvedField('reason'),
        comment: resolvedField('comment', ['client_information', 'clientInformation']),
        note: resolvedField('note', ['master_comment', 'masterComment', 'internal_comment', 'internalComment']),
        tags: hasField('tags') ? normalized.tags : defaults.tags,
        works: normalized.works,
        materials: normalized.materials,
      });
    }

    function repairOrderHeading(number) {
      const normalizedNumber = String(number ?? '').trim();
      return normalizedNumber ? ('ЗАКАЗ-НАРЯД №' + normalizedNumber) : 'ЗАКАЗ-НАРЯД';
    }

    function repairOrderHeadingHtml(number) {
      const normalizedNumber = String(number ?? '').trim();
      return normalizedNumber
        ? ('ЗАКАЗ-НАРЯД <span class="repair-order-number-badge">№' + escapeHtml(normalizedNumber) + '</span>')
        : 'ЗАКАЗ-НАРЯД';
    }

    function repairOrderCardRequiredMessage() {
      return 'Сначала сохраните карточку, чтобы открыть заказ-наряд.';
    }

    function repairOrderResponseCard(data, fallbackOrder = {}) {
      return data?.card || {
        ...(state.activeCard || {}),
        id: state.editingId,
        repair_order: data?.repair_order || fallbackOrder,
      };
    }

    function captureCardEditingContext() {
      const generation = state.viewerStateGeneration;
      const session = state.operatorSessionToken;
      const hydration = state.cardHydrationSeq;
      const editing = state.cardEditingGeneration || 0;
      const repairOrder = state.repairOrderContextGeneration || 0;
      return () => state.viewerStateGeneration === generation && state.operatorSessionToken === session
        && state.cardHydrationSeq === hydration && (state.cardEditingGeneration || 0) === editing
        && (state.repairOrderContextGeneration || 0) === repairOrder;
    }

    function beginCardScopedRequest(stateKey, { allowNew = false } = {}) {
      if (!stateKey || state[stateKey]) return null;
      if (state.cardFormStale) {
        setStatus(els.cardSaveConflict.textContent, true);
        return null;
      }
      const cardId = String(state.editingId || state.activeCard?.id || '').trim();
      if (!allowNew && !cardId) return null;
      const request = {};
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const cardEditingGeneration = state.cardEditingGeneration || 0;
      const cardHydrationSeq = state.cardHydrationSeq;
      state[stateKey] = request;
      const ownsRequest = () => state[stateKey] === request
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken;
      return {
        stateKey,
        request,
        cardId,
        actorName: state.actor,
        expectedUpdatedAt: String(state.activeCard?.updated_at || ''),
        ownsRequest,
        isCurrent: () => ownsRequest()
          && (state.cardEditingGeneration || 0) === cardEditingGeneration
          && state.cardHydrationSeq === cardHydrationSeq
          && String(state.editingId || '').trim() === cardId
          && String(state.activeCard?.id || '').trim() === cardId,
      };
    }

    function finishCardScopedRequest(context) {
      if (!context?.ownsRequest()) return false;
      state[context.stateKey] = null;
      return true;
    }

    function captureRepairOrderMutationContext(request, cardId = '') {
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const repairOrderContextGeneration = state.repairOrderContextGeneration || 0;
      const cardEditingGeneration = state.cardEditingGeneration || 0;
      const cardHydrationSeq = state.cardHydrationSeq;
      const normalizedCardId = String(cardId || '').trim();
      return {
        actorName: state.actor,
        cardId: normalizedCardId,
        expectedUpdatedAt: normalizedCardId && state.activeCard?.id === normalizedCardId
          ? (state.activeCard.updated_at || '')
          : '',
        isCurrent: () => state.repairOrderMutationRequest === request
          && state.viewerStateGeneration === viewerStateGeneration
          && state.operatorSessionToken === operatorSessionToken
          && (state.repairOrderContextGeneration || 0) === repairOrderContextGeneration
          && (!normalizedCardId || (
            String(state.activeCard?.id || state.editingId || '').trim() === normalizedCardId
            && (state.cardEditingGeneration || 0) === cardEditingGeneration
            && state.cardHydrationSeq === cardHydrationSeq
          )),
      };
    }

    function beginRepairOrderMutation(cardId = '', { validateDates = true } = {}) {
      if (state.inventoryMaterialSaving) return null;
      if (state.repairOrderLoading || state.repairOrderWriteReady === false) {
        setStatus(state.repairOrderConflictMessage || 'ДОЖДИТЕСЬ АКТУАЛЬНОЙ ВЕРСИИ ЗАКАЗ-НАРЯДА.', true);
        return null;
      }
      if (repairOrderNeedsVerification(cardId || state.activeCard?.id || state.editingId || '')) {
        setStatus(repairOrderVerificationMessage(cardId), true);
        return null;
      }
      if (state.repairOrderMutationRequest) return null;
      if (validateDates && !repairOrderIsoFieldsValid()) return null;
      if (!desktopRepairOrderTextWithinLimits()) return null;
      state.repairOrderOpenRequest = null;
      const request = {};
      state.repairOrderMutationRequest = request;
      state.repairOrderSaveInFlight = true;
      const controls = [els.repairOrderModal, els.repairOrderPaymentsModal]
        .flatMap((root) => Array.from(root?.querySelectorAll('input, textarea, select, button') || []))
        .filter((control) => !control.matches('[data-close]'));
      const disabledStates = controls.map((control) => [control, control.disabled]);
      controls.forEach((control) => {
        control.disabled = true;
      });
      return { request, context: captureRepairOrderMutationContext(request, cardId), disabledStates };
    }

    function finishRepairOrderMutation(mutation) {
      if (!mutation || state.repairOrderMutationRequest !== mutation.request) return false;
      state.repairOrderMutationRequest = null;
      state.repairOrderSaveInFlight = false;
      state.repairOrderSavePromise = null;
      mutation.disabledStates.forEach(([control, disabled]) => { control.disabled = disabled; });
      const order = readRepairOrderFromForm();
      syncRepairOrderEditingState(order);
      syncRepairOrderCloseButtonState(order);
      syncRepairOrderSaveDirtyState();
      return true;
    }

    async function ensureRepairOrderCard() {
      if (state.editingId && state.activeCard?.id) return state.activeCard;
      if (state.editingId) return { id: state.editingId, repair_order: state.activeCard?.repair_order || {} };
      if (!cardVehicleNumbersCanSave() || !cardVehicleTextCanSave()) return null;
      const isCurrent = captureCardSaveWorkspace();
      const payload = currentCardPayload();
      if (!cardMileageCanSave(payload.vehicle_profile)) return null;
      if (!payload.title) {
        const repairOrder = readRepairOrderFromForm();
        payload.title = repairOrder.reason || repairOrder.vehicle || 'Заказ-наряд';
        if (!payload.vehicle && repairOrder.vehicle) payload.vehicle = repairOrder.vehicle;
      }
      if (!payload.title) {
        setStatus(CARD_TITLE_REQUIRED_MESSAGE, true);
        els.cardTitle.focus();
        return null;
      }
      if (!cardTextCanSave(payload)) return null;
      const data = await persistCardPayload(payload);
      if (!isCurrent()) return null;
      const savedCard = data?.card || null;
      if (!savedCard?.id) {
        setStatus(repairOrderCardRequiredMessage(), true);
        return null;
      }
      applyCardModalState(savedCard);
      await refreshSnapshot(true);
      return isCurrent() ? savedCard : null;
    }

    async function requireRepairOrderCardId() {
      if (els.repairOrderModal?.classList?.contains('is-open') && !repairOrderIsoFieldsValid()) return '';
      if (state.editingId) return state.editingId;
      const preparedCard = await ensureRepairOrderCard();
      return preparedCard?.id || '';
    }

    function applyRepairOrderCardUpdate(updatedCard, fallbackOrder = {}) {
      const previousCard = state.activeCard?.id === updatedCard?.id ? state.activeCard : null;
      const responseOrder = updatedCard?.repair_order || fallbackOrder;
      const nextCard = {
        ...(previousCard || {}),
        ...(updatedCard || {}),
        repair_order: responseOrder,
      };
      // The order needs the latest revision, but the underlying form still shows its original fields.
      if (previousCard && els.cardModal?.classList.contains('is-open')
          && !mobileCardEditableFieldsMatch(previousCard, nextCard)) {
        state.cardFormStale = true;
        els.cardSaveConflict?.classList.remove('hidden');
      }
      state.activeCard = nextCard;
      state.activeCardIsFull = previousCard ? state.activeCardIsFull : Boolean(nextCard?.id);
      if (state.mobileCard?.id === nextCard?.id) state.mobileCard = nextCard;
      applySavedCardLocalPatch(nextCard);
      syncCardArchiveAction(nextCard);
      const nextOrder = repairOrderCardDraft(nextCard, responseOrder);
      applyRepairOrderToForm(nextOrder);
      refreshRepairOrderEntry(nextCard);
      return nextOrder;
    }

    function repairOrderRowInputHtml(fieldName, value) {
      const isNumeric = fieldName === 'quantity' || fieldName === 'cost_price' || fieldName === 'price';
      return '<input class="repair-order-table__input' + (isNumeric ? ' repair-order-table__input--num' : '') + '" type="text"' + (isNumeric ? ' inputmode="decimal"' : '') + ' data-repair-order-cell="' + escapeHtml(fieldName) + '" value="' + escapeHtml(value) + '">';
    }

    function repairOrderExecutorOptionsHtml(selectedId, selectedName = '') {
      const options = ['<option value="">—</option>'];
      if (!selectedId && selectedName) {
        options.push('<option value="" data-legacy selected>' + escapeHtml(selectedName) + ' (без привязки)</option>');
      }
      const employees = (Array.isArray(state.employeeNames) ? state.employeeNames : (state.employees || [])).filter((item) => item && item.is_active);
      const rendered = new Set();
      employees.forEach((employee) => {
        const employeeId = String(employee.id || '').trim();
        if (!employeeId || rendered.has(employeeId)) return;
        rendered.add(employeeId);
        options.push(
          '<option value="' + escapeHtml(employeeId) + '"' + (employeeId === selectedId ? ' selected' : '') + '>' + escapeHtml(employee.name || 'Сотрудник') + '</option>'
        );
      });
      if (selectedId && !rendered.has(selectedId)) {
        options.push('<option value="' + escapeHtml(selectedId) + '" data-fallback-name="' + escapeHtml(selectedName) + '" selected>' + escapeHtml(selectedName || 'Сотрудник') + '</option>');
      }
      return options.join('');
    }

    function repairOrderWorkExecutorCellHtml(normalized) {
      const salaryGearHtml = operatorCanAccessEmployeesCashboxes()
        ? '<button class="repair-order-work-salary-gear' + (normalized.work_salary_override_enabled === 'true' ? ' is-active' : '') + '" type="button" title="НАСТРОИТЬ НАЧИСЛЕНИЕ" aria-label="НАСТРОИТЬ НАЧИСЛЕНИЕ" data-repair-order-work-salary-gear>⚙</button>'
        : '';
      return '<div class="repair-order-executor-cell">'
        + repairOrderExecutorSelectHtml(normalized)
        + salaryGearHtml
        + '</div>';
    }

    function repairOrderExecutorSelectHtml(row) {
      return '<select class="repair-order-table__select" data-repair-order-cell="executor_id" data-original-id="' + escapeHtml(row.executor_id) + '" data-original-name="' + escapeHtml(row.executor_name) + '">'
        + repairOrderExecutorOptionsHtml(row.executor_id, row.executor_name) + '</select>';
    }

    function repairOrderRowHtml(section, row, index) {
      const normalized = normalizeRepairOrderRow(row);
      const totalValue = repairOrderResolvedRowTotalValue(normalized);
      const hasDisplayTotal = totalValue !== null || Boolean(normalized.total);
      const catalogCell = section === 'materials'
        ? ('<td>' + repairOrderRowInputHtml('catalog_number', normalized.catalog_number) + '</td>')
        : '';
      const executorCell = section === 'works'
        ? '<td>' + repairOrderWorkExecutorCellHtml(normalized) + '</td>'
        : '';
      const materialCostCell = section === 'materials'
        ? '<td class="repair-order-table__numeric">' + repairOrderRowInputHtml('cost_price', normalized.cost_price) + '</td>'
        : '';
      const materialExecutorCell = section === 'materials'
        ? '<td>' + repairOrderExecutorSelectHtml(normalized) + '</td>'
        : '';
      const inventoryHiddenFields = section === 'materials'
        ? '<input type="hidden" data-repair-order-row-field="inventory_item_id" value="' + escapeHtml(normalized.inventory_item_id) + '">'
          + '<input type="hidden" data-repair-order-row-field="inventory_movement_id" value="' + escapeHtml(normalized.inventory_movement_id) + '">'
          + '<input type="hidden" data-repair-order-row-field="inventory_unit" value="' + escapeHtml(normalized.inventory_unit) + '">'
        : '';
      return '<tr data-repair-order-row="' + escapeHtml(section) + '" data-repair-order-row-id="' + escapeHtml(normalized.id) + '" data-repair-order-total-raw="' + escapeHtml(normalized.total) + '" data-repair-order-work-executor-id="' + escapeHtml(normalized.work_executor_id_snapshot) + '" data-repair-order-work-executor-name="' + escapeHtml(normalized.work_executor_name_snapshot) + '" data-repair-order-work-quantity="' + escapeHtml(normalized.work_quantity_snapshot) + '" data-repair-order-work-price="' + escapeHtml(normalized.work_price_snapshot) + '" data-repair-order-work-total="' + escapeHtml(normalized.work_total_snapshot) + '" data-repair-order-salary-mode="' + escapeHtml(normalized.salary_mode_snapshot) + '" data-repair-order-base-salary="' + escapeHtml(normalized.base_salary_snapshot) + '" data-repair-order-work-percent="' + escapeHtml(normalized.work_percent_snapshot) + '" data-repair-order-salary-amount="' + escapeHtml(normalized.salary_amount) + '" data-repair-order-salary-accrued-at="' + escapeHtml(normalized.salary_accrued_at) + '" data-repair-order-work-salary-override-enabled="' + escapeHtml(normalized.work_salary_override_enabled) + '" data-repair-order-work-salary-guarantee="' + escapeHtml(normalized.work_salary_guarantee) + '" data-repair-order-work-salary-percent-override="' + escapeHtml(normalized.work_salary_percent_override) + '" data-repair-order-work-salary-cost-price="' + escapeHtml(normalized.work_salary_cost_price) + '" data-repair-order-work-salary-note="' + escapeHtml(normalized.work_salary_note) + '" data-repair-order-material-executor-id="' + escapeHtml(normalized.material_executor_id_snapshot) + '" data-repair-order-material-executor-name="' + escapeHtml(normalized.material_executor_name_snapshot) + '" data-repair-order-material-quantity="' + escapeHtml(normalized.material_quantity_snapshot) + '" data-repair-order-material-price="' + escapeHtml(normalized.material_price_snapshot) + '" data-repair-order-material-cost-price="' + escapeHtml(normalized.material_cost_price_snapshot) + '" data-repair-order-material-percent="' + escapeHtml(normalized.material_percent_snapshot) + '" data-repair-order-material-profit="' + escapeHtml(normalized.material_profit) + '" data-repair-order-material-salary-amount="' + escapeHtml(normalized.material_salary_amount) + '" data-repair-order-material-salary-accrued-at="' + escapeHtml(normalized.material_salary_accrued_at) + '">' +
        '<td>' + inventoryHiddenFields + repairOrderRowInputHtml('name', normalized.name) + '</td>' +
        materialExecutorCell +
        catalogCell +
        executorCell +
        '<td class="repair-order-table__numeric">' + repairOrderRowInputHtml('quantity', normalized.quantity) + '</td>' +
        materialCostCell +
        '<td class="repair-order-table__numeric">' + repairOrderRowInputHtml('price', normalized.price) + '</td>' +
        '<td class="repair-order-table__numeric"><div class="repair-order-cell-total" data-repair-order-row-total data-empty="' + (hasDisplayTotal ? 'false' : 'true') + '">' + escapeHtml(hasDisplayTotal ? repairOrderFormatMoney(totalValue ?? normalized.total) : '-') + '</div></td>' +
        '<td class="repair-order-table__action"><button class="btn btn--ghost repair-order-row-remove" type="button" data-remove-repair-order-row="' + escapeHtml(section) + '" data-row-index="' + escapeHtml(index) + '">&times;</button></td>' +
        '</tr>';
    }

    function readRepairOrderRowElement(row) {
      const executorSelect = row.querySelector('[data-repair-order-cell="executor_id"]');
      const selectedOption = executorSelect instanceof HTMLSelectElement ? executorSelect.options[executorSelect.selectedIndex] : null;
      const originalExecutor = executorSelect instanceof HTMLSelectElement && !executorSelect.dataset.changed
        && executorSelect.value === executorSelect.dataset.originalId;
      const quantityValue = row.querySelector('[data-repair-order-cell="quantity"]')?.value;
      const priceValue = row.querySelector('[data-repair-order-cell="price"]')?.value;
      return normalizeRepairOrderRow({
        id: row.dataset.repairOrderRowId || '',
        name: row.querySelector('[data-repair-order-cell="name"]')?.value,
        catalog_number: row.querySelector('[data-repair-order-cell="catalog_number"]')?.value,
        quantity: quantityValue,
        cost_price: row.querySelector('[data-repair-order-cell="cost_price"]')?.value,
        price: priceValue,
        total: row.dataset.repairOrderTotalRaw || '',
        executor_id: executorSelect instanceof HTMLSelectElement ? executorSelect.value : '',
        executor_name: originalExecutor || selectedOption?.hasAttribute('data-legacy') ? executorSelect.dataset.originalName : (executorSelect?.value ? (selectedOption?.dataset.fallbackName ?? selectedOption?.textContent) : ''),
        work_executor_id_snapshot: row.dataset.repairOrderWorkExecutorId || '',
        work_executor_name_snapshot: row.dataset.repairOrderWorkExecutorName || '',
        work_quantity_snapshot: row.dataset.repairOrderWorkQuantity || '',
        work_price_snapshot: row.dataset.repairOrderWorkPrice || '',
        work_total_snapshot: row.dataset.repairOrderWorkTotal || '',
        salary_mode_snapshot: row.dataset.repairOrderSalaryMode || '',
        base_salary_snapshot: row.dataset.repairOrderBaseSalary || '',
        work_percent_snapshot: row.dataset.repairOrderWorkPercent || '',
        salary_amount: row.dataset.repairOrderSalaryAmount || '',
        salary_accrued_at: row.dataset.repairOrderSalaryAccruedAt || '',
        work_salary_override_enabled: row.dataset.repairOrderWorkSalaryOverrideEnabled || '',
        work_salary_guarantee: row.dataset.repairOrderWorkSalaryGuarantee || '',
        work_salary_percent_override: row.dataset.repairOrderWorkSalaryPercentOverride || '',
        work_salary_cost_price: row.dataset.repairOrderWorkSalaryCostPrice || '',
        work_salary_note: row.dataset.repairOrderWorkSalaryNote || '',
        material_executor_id_snapshot: row.dataset.repairOrderMaterialExecutorId || '',
        material_executor_name_snapshot: row.dataset.repairOrderMaterialExecutorName || '',
        material_quantity_snapshot: row.dataset.repairOrderMaterialQuantity || '',
        material_price_snapshot: row.dataset.repairOrderMaterialPrice || '',
        material_cost_price_snapshot: row.dataset.repairOrderMaterialCostPrice || '',
        material_percent_snapshot: row.dataset.repairOrderMaterialPercent || '',
        material_profit: row.dataset.repairOrderMaterialProfit || '',
        material_salary_amount: row.dataset.repairOrderMaterialSalaryAmount || '',
        material_salary_accrued_at: row.dataset.repairOrderMaterialSalaryAccruedAt || '',
        inventory_item_id: row.querySelector('[data-repair-order-row-field="inventory_item_id"]')?.value || '',
        inventory_movement_id: row.querySelector('[data-repair-order-row-field="inventory_movement_id"]')?.value || '',
        inventory_unit: row.querySelector('[data-repair-order-row-field="inventory_unit"]')?.value || '',
      });
    }

    function readRepairOrderRows(section) {
      const body = repairOrderRowsBody(section);
      return Array.from(body.querySelectorAll('tr[data-repair-order-row]')).map((row) => readRepairOrderRowElement(row)).filter(repairOrderRowHasAnyData);
    }

    function operatorDefaultMaterialExecutor() {
      const employeeId = String(state.operatorProfile?.user?.employee_id || '').trim();
      const employee = operatorEmployeeById(employeeId);
      if (!employee || !employee.is_active) return {};
      return {
        executor_id: String(employee.id || '').trim(),
        executor_name: String(employee.name || '').trim(),
      };
    }

    function repairOrderWorkSalaryPercentForRow(rowData) {
      const overrideEnabled = repairOrderNormalizeBool(rowData?.work_salary_override_enabled || '') === 'true';
      const rawOverridePercent = rowData?.work_salary_percent_override ?? '';
      if (overrideEnabled) return repairOrderNormalizePercentRaw(rawOverridePercent || '0') || '0';
      const employee = operatorEmployeeById(rowData?.executor_id || '');
      return repairOrderNormalizePercentRaw(employee?.work_percent || '');
    }

    function repairOrderWorkSalaryPreview(rowData, guaranteeValue = null, percentValue = null, costPriceValue = null) {
      const normalized = normalizeRepairOrderRow(rowData || {});
      const total = repairOrderResolvedRowTotalValue(normalized) ?? 0;
      const guarantee = repairOrderParseNumber(guaranteeValue ?? normalized.work_salary_guarantee) ?? 0;
      const percent = repairOrderParseNumber(percentValue ?? repairOrderWorkSalaryPercentForRow(normalized)) ?? 0;
      const costPrice = repairOrderParseNumber(costPriceValue ?? normalized.work_salary_cost_price) ?? 0;
      const safeGuarantee = Math.max(guarantee, 0);
      const safePercent = Math.min(Math.max(percent, 0), 100);
      const safeCostPrice = Math.max(costPrice, 0);
      const percentBase = Math.max(total - safeGuarantee - safeCostPrice, 0);
      const accrued = safeGuarantee + (percentBase * safePercent / 100);
      return {
        total: repairOrderRoundMoney(total),
        guarantee: repairOrderRoundMoney(safeGuarantee),
        percent: repairOrderRoundMoney(safePercent),
        costPrice: repairOrderRoundMoney(safeCostPrice),
        percentBase: repairOrderRoundMoney(percentBase),
        servicePercent: repairOrderRoundMoney(100 - safePercent),
        accrued: repairOrderRoundMoney(accrued),
      };
    }

    function syncRepairOrderWorkSalaryGear(row) {
      if (!(row instanceof HTMLElement)) return;
      const gear = row.querySelector('[data-repair-order-work-salary-gear]');
      if (!(gear instanceof HTMLElement)) return;
      const active = repairOrderNormalizeBool(row.dataset.repairOrderWorkSalaryOverrideEnabled || '') === 'true';
      gear.classList.toggle('is-active', active);
      gear.setAttribute('aria-pressed', active ? 'true' : 'false');
    }

    function closeRepairOrderWorkSalaryPopover() {
      state.repairOrderWorkSalaryRow = null;
      if (!els.repairOrderWorkSalaryPopover) return;
      els.repairOrderWorkSalaryPopover.classList.remove('is-open');
      els.repairOrderWorkSalaryPopover.hidden = true;
    }

    function positionRepairOrderWorkSalaryPopover(anchor) {
      const popover = els.repairOrderWorkSalaryPopover;
      if (!popover || !(anchor instanceof HTMLElement)) return;
      const rect = anchor.getBoundingClientRect();
      const width = Math.min(380, Math.max(260, window.innerWidth - 24));
      popover.style.width = width + 'px';
      popover.style.left = '12px';
      popover.style.top = '12px';
      const measured = popover.getBoundingClientRect();
      const popoverWidth = measured.width || width;
      const popoverHeight = measured.height || 260;
      const left = Math.min(Math.max(rect.right - popoverWidth, 12), window.innerWidth - popoverWidth - 12);
      let top = rect.bottom + 6;
      if (top + popoverHeight > window.innerHeight - 12) {
        top = Math.max(12, rect.top - popoverHeight - 6);
      }
      popover.style.left = Math.round(left) + 'px';
      popover.style.top = Math.round(top) + 'px';
    }

    function syncRepairOrderWorkSalaryPopoverPreview() {
      const row = state.repairOrderWorkSalaryRow;
      if (!(row instanceof HTMLElement)) return;
      const rowData = readRepairOrderRowElement(row);
      const preview = repairOrderWorkSalaryPreview(
        rowData,
        els.repairOrderWorkSalaryGuarantee?.value || '',
        els.repairOrderWorkSalaryPercent?.value || '',
        els.repairOrderWorkSalaryCostPrice?.value || ''
      );
      if (els.repairOrderWorkSalaryTotal) els.repairOrderWorkSalaryTotal.textContent = repairOrderFormatRubles(preview.total);
      if (els.repairOrderWorkSalaryCostPreview) els.repairOrderWorkSalaryCostPreview.textContent = repairOrderFormatRubles(preview.costPrice);
      if (els.repairOrderWorkSalaryServicePercent) els.repairOrderWorkSalaryServicePercent.textContent = repairOrderNumberToRaw(preview.servicePercent) + '%';
      if (els.repairOrderWorkSalaryAmount) els.repairOrderWorkSalaryAmount.textContent = repairOrderFormatRubles(preview.accrued);
    }

    function openRepairOrderWorkSalaryPopover(button) {
      if (!operatorCanAccessEmployeesCashboxes()) {
        closeRepairOrderWorkSalaryPopover();
        return;
      }
      const row = button?.closest?.('tr[data-repair-order-row]');
      if (!(row instanceof HTMLElement)) return;
      const rowData = readRepairOrderRowElement(row);
      state.repairOrderWorkSalaryRow = row;
      if (els.repairOrderWorkSalaryTitle) {
        els.repairOrderWorkSalaryTitle.textContent = rowData.name || 'РАБОТА БЕЗ НАЗВАНИЯ';
      }
      if (els.repairOrderWorkSalaryMeta) {
        els.repairOrderWorkSalaryMeta.textContent = rowData.executor_name ? ('ИСПОЛНИТЕЛЬ: ' + rowData.executor_name) : 'ИСПОЛНИТЕЛЬ НЕ ВЫБРАН';
      }
      if (els.repairOrderWorkSalaryGuarantee) {
        els.repairOrderWorkSalaryGuarantee.value = rowData.work_salary_guarantee || '';
      }
      if (els.repairOrderWorkSalaryPercent) {
        els.repairOrderWorkSalaryPercent.value = repairOrderWorkSalaryPercentForRow(rowData);
      }
      if (els.repairOrderWorkSalaryCostPrice) {
        els.repairOrderWorkSalaryCostPrice.value = rowData.work_salary_cost_price || '';
      }
      if (els.repairOrderWorkSalaryPopover) {
        els.repairOrderWorkSalaryPopover.hidden = false;
        els.repairOrderWorkSalaryPopover.classList.add('is-open');
        syncRepairOrderWorkSalaryPopoverPreview();
        positionRepairOrderWorkSalaryPopover(button);
      }
      els.repairOrderWorkSalaryGuarantee?.focus?.({ preventScroll: true });
    }

    function applyRepairOrderWorkSalaryPopover() {
      if (!operatorCanAccessEmployeesCashboxes()) {
        closeRepairOrderWorkSalaryPopover();
        return;
      }
      const row = state.repairOrderWorkSalaryRow;
      if (!(row instanceof HTMLElement)) return;
      const guarantee = repairOrderNormalizeNonNegativeRaw(els.repairOrderWorkSalaryGuarantee?.value || '');
      const percent = repairOrderNormalizePercentRaw(els.repairOrderWorkSalaryPercent?.value || '');
      const costPrice = repairOrderNormalizeNonNegativeRaw(els.repairOrderWorkSalaryCostPrice?.value || '');
      row.dataset.repairOrderWorkSalaryOverrideEnabled = 'true';
      row.dataset.repairOrderWorkSalaryGuarantee = guarantee || '0';
      row.dataset.repairOrderWorkSalaryPercentOverride = percent || '0';
      row.dataset.repairOrderWorkSalaryCostPrice = costPrice || '0';
      row.dataset.repairOrderSalaryAmount = '';
      row.dataset.repairOrderSalaryAccruedAt = '';
      syncRepairOrderWorkSalaryGear(row);
      closeRepairOrderWorkSalaryPopover();
      setStatus('НАСТРОЙКА НАЧИСЛЕНИЯ СТРОКИ СОХРАНЕНА В ЧЕРНОВИКЕ.', false);
    }

    function resetRepairOrderWorkSalaryOverride() {
      if (!operatorCanAccessEmployeesCashboxes()) {
        closeRepairOrderWorkSalaryPopover();
        return;
      }
      const row = state.repairOrderWorkSalaryRow;
      if (!(row instanceof HTMLElement)) return;
      row.dataset.repairOrderWorkSalaryOverrideEnabled = '';
      row.dataset.repairOrderWorkSalaryGuarantee = '';
      row.dataset.repairOrderWorkSalaryPercentOverride = '';
      row.dataset.repairOrderWorkSalaryCostPrice = '';
      row.dataset.repairOrderWorkSalaryNote = '';
      row.dataset.repairOrderSalaryAmount = '';
      row.dataset.repairOrderSalaryAccruedAt = '';
      syncRepairOrderWorkSalaryGear(row);
      closeRepairOrderWorkSalaryPopover();
      setStatus('ИНДИВИДУАЛЬНОЕ НАЧИСЛЕНИЕ СТРОКИ СБРОШЕНО.', false);
    }

    function syncRepairOrderSectionTotals(section, rows) {
      const body = repairOrderRowsBody(section);
      let subtotal = 0;
      Array.from(body.querySelectorAll('tr[data-repair-order-row]')).forEach((row) => {
        const normalized = readRepairOrderRowElement(row);
        rows?.push(normalized);
        const totalValue = repairOrderResolvedRowTotalValue(normalized);
        subtotal += totalValue ?? (repairOrderParseNumber(normalized.total) ?? 0);
        if (row.dataset.repairOrderTotalRaw === normalized.total) return;
        const hasDisplayTotal = totalValue !== null || Boolean(normalized.total);
        row.dataset.repairOrderTotalRaw = normalized.total;
        const totalCell = row.querySelector('[data-repair-order-row-total]');
        if (totalCell) {
          totalCell.textContent = hasDisplayTotal ? repairOrderFormatMoney(totalValue ?? normalized.total) : '-';
          totalCell.dataset.empty = hasDisplayTotal ? 'false' : 'true';
        }
      });
      const roundedSubtotal = repairOrderRoundMoney(subtotal);
      document.querySelectorAll('[data-repair-order-total="' + section + '"]').forEach((node) => {
        node.textContent = repairOrderFormatMoney(roundedSubtotal);
      });
      return roundedSubtotal;
    }

    function syncRepairOrderTotals() {
      const rows = { works: [], materials: [] };
      const worksTotal = syncRepairOrderSectionTotals('works', rows.works);
      const materialsTotal = syncRepairOrderSectionTotals('materials', rows.materials);
      const subtotal = repairOrderRoundMoney(worksTotal + materialsTotal);
      syncRepairOrderPaymentMethodFromPayments();
      const summary = repairOrderSummaryValue(subtotal, state.repairOrderPayments);
      state.repairOrderSummary = summary;
      if (els.repairOrderPrepayment) {
        els.repairOrderPrepayment.value = repairOrderNumberToRaw(summary.total_paid);
      }
      document.querySelectorAll('[data-repair-order-total="subtotal"]').forEach((node) => {
        node.textContent = repairOrderFormatMoney(summary.base_total);
      });
      document.querySelectorAll('[data-repair-order-total="cashless_due"]').forEach((node) => {
        node.textContent = repairOrderFormatMoney(summary.noncash_due);
      });
      document.querySelectorAll('[data-repair-order-total="cash_due"]').forEach((node) => {
        node.textContent = repairOrderFormatMoney(summary.cash_due);
      });
      document.querySelectorAll('[data-repair-order-total="taxes"]').forEach((node) => {
        node.textContent = repairOrderFormatMoney(summary.taxes_and_fees);
      });
      document.querySelectorAll('[data-repair-order-total="prepayment"]').forEach((node) => {
        node.textContent = repairOrderFormatMoney(summary.total_paid);
      });
      document.querySelectorAll('[data-repair-order-total-block="taxes"]').forEach((node) => {
        node.classList.toggle('is-hidden', summary.taxes_and_fees === 0);
      });
      renderRepairOrderCloseButton(els.repairOrderStatus.dataset.status, summary);
      return rows;
    }

    function renderRepairOrderPayments({ syncTotals = true } = {}) {
      const payments = Array.isArray(state.repairOrderPayments) ? state.repairOrderPayments : [];
      const paymentMethod = syncRepairOrderPaymentMethodFromPayments();
      const subtotal = repairOrderRoundMoney(syncRepairOrderSectionTotals('works') + syncRepairOrderSectionTotals('materials'));
      const summary = repairOrderSummaryValue(subtotal, payments);
      const total = summary.total_paid;
      const due = summary.cash_due;
      if (els.repairOrderPaymentsMeta) {
        const latestPayment = payments.length ? payments[payments.length - 1] : null;
        const latestText = latestPayment
          ? ('Последняя оплата: ' + (String(latestPayment?.paid_at || '').trim() || 'дата не указана') + ' | Кем: ' + (String(latestPayment?.actor_name || '').trim() || 'оператор не указан') + ' | Касса: ' + (String(latestPayment?.cashbox_name || '').trim() || 'касса не указана'))
          : '';
        els.repairOrderPaymentsMeta.innerHTML =
          '<div class="repair-order-payments-stats">'
            + '<div class="repair-order-payments-stat"><span>Оплат:</span><strong>' + escapeHtml(String(payments.length)) + '</strong></div>'
            + '<div class="repair-order-payments-stat"><span>Внесено:</span><strong>' + escapeHtml(repairOrderFormatMoney(total)) + '</strong></div>'
            + '<div class="repair-order-payments-stat"><span>К доплате:</span><strong>' + escapeHtml(repairOrderFormatMoney(due)) + '</strong></div>'
          + '</div>'
          + (latestText ? '<div class="repair-order-payments-subline">' + escapeHtml(latestText) + '</div>' : '');
      }
      if (els.repairOrderPaymentsList) {
        const correctionActive = Boolean(state.activeCard?.repair_order?.correction_active
          || Object.keys(state.activeCard?.repair_order?.active_correction || {}).length);
        const removeDisabled = state.repairOrderMutationRequest || repairOrderNeedsVerification() || correctionActive ? ' disabled' : '';
        els.repairOrderPaymentsList.innerHTML = payments.length ? payments.slice().reverse().map((item) => {
          const note = String(item?.note || '').trim() || 'Без комментария';
          const paidAt = String(item?.paid_at || '').trim() || 'Дата не указана';
          const method = repairOrderPaymentMethodLabel(item?.payment_method || 'cash');
          const actorName = String(item?.actor_name || '').trim() || 'Оператор не указан';
          const cashboxName = String(item?.cashbox_name || '').trim() || 'Касса не указана';
          const cashTransactionId = String(item?.cash_transaction_id || '').trim();
          const paymentStatus = item?._uncertain
            ? 'результат не подтвержден'
            : item?._saving
            ? 'черновик'
            : (item?._error ? 'ошибка записи' : (cashTransactionId ? 'сохранено в кассу' : 'legacy без движения'));
          const serviceHint = cashTransactionId ? (' | CT ' + cashTransactionId.slice(0, 8)) : '';
          return '<div class="repair-order-payment-row">'
            + '<div class="repair-order-payment-row__badge">' + escapeHtml(method) + '</div>'
            + '<div class="repair-order-payment-row__body">'
              + '<div class="repair-order-payment-row__line">' + escapeHtml(note) + '</div>'
              + '<div class="repair-order-payment-row__subline">' + escapeHtml('Когда: ' + paidAt + ' | Кем: ' + actorName + ' | Касса: ' + cashboxName + ' | ' + paymentStatus + serviceHint) + '</div>'
            + '</div>'
            + '<div class="repair-order-payment-row__amount">' + escapeHtml(repairOrderFormatMoney(item?.amount ?? 0)) + '</div>'
            + '<button class="btn btn--ghost repair-order-payment-row__remove" type="button" data-remove-repair-order-payment="' + escapeHtml(item.id) + '"'
              + ' data-payment-transaction-id="' + escapeHtml(cashTransactionId) + '" aria-label="Удалить оплату"' + removeDisabled + '>&times;</button>'
            + '</div>';
        }).join('') : '<div class="cashboxes-empty">Оплат пока нет.</div>';
      }
      if (syncTotals) syncRepairOrderTotals();
    }

    async function openRepairOrderPaymentsModal() {
      if (state.repairOrderPaymentCashboxesRequest) return;
      if (state.repairOrderLoading || state.repairOrderWriteReady === false) {
        setStatus(state.repairOrderConflictMessage || 'ДОЖДИТЕСЬ АКТУАЛЬНОЙ ВЕРСИИ ЗАКАЗ-НАРЯДА.', true);
        return;
      }
      ensureRepairOrderPaymentsModalUi();
      bindRepairOrderPaymentsUiEvents();
      const request = {};
      state.repairOrderPaymentCashboxesRequest = request;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const repairOrderContextGeneration = state.repairOrderContextGeneration || 0;
      const cardEditingGeneration = state.cardEditingGeneration || 0;
      const cardHydrationSeq = state.cardHydrationSeq;
      const cardId = String(state.activeCard?.id || state.editingId || '').trim();
      const workspaceCurrent = () => state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken
        && (state.repairOrderContextGeneration || 0) === repairOrderContextGeneration
        && (state.cardEditingGeneration || 0) === cardEditingGeneration
        && state.cardHydrationSeq === cardHydrationSeq
        && String(state.activeCard?.id || state.editingId || '').trim() === cardId;
      const context = {
        isCurrent: () => state.repairOrderPaymentCashboxesRequest === request && workspaceCurrent(),
      };
      try {
        const cashboxes = await ensureRepairOrderPaymentCashboxes(context);
        if (!cashboxes || !context.isCurrent()) return;
        renderRepairOrderPayments();
        syncRepairOrderEditingState(repairOrderCardDraft(state.activeCard, state.activeCard?.repair_order || {}));
        pushModal('repair-order-payments', els.repairOrderPaymentsModal, { parentKey: 'repair-order' });
        window.setTimeout(() => {
          if (workspaceCurrent() && els.repairOrderPaymentsModal?.classList?.contains('is-open')) {
            els.repairOrderPaymentAmount?.focus();
          }
        }, 0);
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        if (state.repairOrderPaymentCashboxesRequest === request) {
          state.repairOrderPaymentCashboxesRequest = null;
        }
      }
    }

    function repairOrderPaymentHasDraft() {
      return Boolean(els.repairOrderPaymentsModal?.classList.contains('is-open')
        && (String(els.repairOrderPaymentAmount?.value || '').trim() || String(els.repairOrderPaymentNote?.value || '').trim()));
    }

    function closeRepairOrderPaymentsModal({ discardConfirmed = false } = {}) {
      if (state.repairOrderMutationRequest || state.inventoryMaterialSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ.', false);
        return false;
      }
      if (!discardConfirmed && repairOrderPaymentHasDraft() && !window.confirm('Отменить несохранённые данные оплаты?')) return false;
      state.repairOrderPaymentCashboxesRequest = null;
      popModal('repair-order-payments');
      if (els.repairOrderPaymentAmount) els.repairOrderPaymentAmount.value = '';
      if (els.repairOrderPaymentNote) els.repairOrderPaymentNote.value = '';
      return true;
    }

    function repairOrderPaymentNeedsVerification(cardId = state.activeCard?.id || state.editingId || '') {
      const pendingCardId = String(state.repairOrderPaymentVerificationPending || '').trim();
      const normalizedCardId = String(cardId || '').trim();
      return Boolean(pendingCardId) && (pendingCardId === 'unknown' || pendingCardId === normalizedCardId);
    }

    function repairOrderWriteNeedsVerification(cardId = state.activeCard?.id || state.editingId || '') {
      const pendingCardId = String(state.repairOrderWriteVerificationPending || '').trim();
      const normalizedCardId = String(cardId || '').trim();
      return Boolean(pendingCardId) && (pendingCardId === 'unknown' || pendingCardId === normalizedCardId);
    }

    function repairOrderNeedsVerification(cardId = state.activeCard?.id || state.editingId || '') {
      return repairOrderPaymentNeedsVerification(cardId) || repairOrderWriteNeedsVerification(cardId);
    }

    function repairOrderPaymentVerificationMessage() {
      return 'ИСХОД ПРЕДЫДУЩЕЙ ОПЕРАЦИИ С ОПЛАТОЙ НЕ ПОДТВЕРЖДЕН. НЕ ПОВТОРЯЙТЕ ЕЕ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.';
    }

    function repairOrderVerificationMessage(cardId = state.activeCard?.id || state.editingId || '') {
      return repairOrderPaymentNeedsVerification(cardId)
        ? repairOrderPaymentVerificationMessage()
        : 'ИСХОД ПРЕДЫДУЩЕЙ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ НЕ ПОДТВЕРЖДЕН. НЕ ПОВТОРЯЙТЕ ЕЕ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.';
    }

    function markRepairOrderPaymentVerificationPending(cardId) {
      const normalizedCardId = String(cardId || '').trim();
      state.repairOrderPaymentVerificationPending = normalizedCardId || 'unknown';
      if (normalizedCardId) state.fullCardCache?.delete(normalizedCardId);
    }

    function markRepairOrderWriteVerificationPending(cardId) {
      const normalizedCardId = String(cardId || '').trim();
      state.repairOrderWriteVerificationPending = normalizedCardId || 'unknown';
      if (normalizedCardId) state.fullCardCache?.delete(normalizedCardId);
    }

    function clearRepairOrderPaymentVerificationPending(cardId) {
      if (repairOrderPaymentNeedsVerification(cardId)) state.repairOrderPaymentVerificationPending = '';
    }

    function clearRepairOrderVerificationPending(cardId) {
      clearRepairOrderPaymentVerificationPending(cardId);
      if (repairOrderWriteNeedsVerification(cardId)) state.repairOrderWriteVerificationPending = '';
    }

    async function deleteRepairOrderPayment(paymentId, transactionId) {
      const normalizedPaymentId = String(paymentId || '').trim();
      if (!normalizedPaymentId) return;
      if (state.activeCard?.repair_order?.correction_active
          || Object.keys(state.activeCard?.repair_order?.active_correction || {}).length) {
        setStatus('Платежи нельзя удалять во время корректировки заказ-наряда.', true);
        return;
      }
      if (repairOrderNeedsVerification()) {
        setStatus(repairOrderVerificationMessage(), true);
        return;
      }
      const previousPayments = (state.repairOrderPayments || []).slice();
      const selected = repairOrderPaymentToRemove(previousPayments, normalizedPaymentId, transactionId);
      if (!selected) return;
      const nextPayments = previousPayments.filter((item) => item !== selected);
      const cardId = String(state.activeCard?.id || state.editingId || '').trim();
      const mutation = beginRepairOrderMutation(cardId);
      if (!mutation) return;
      const { request, context } = mutation;
      state.repairOrderPayments = nextPayments;
      renderRepairOrderPayments();
      scheduleRepairOrderSaveDirtyStateSync();
      try {
        const persisted = await persistRepairOrderRecord({ silent: true, request });
        if (!persisted) {
          if (context.isCurrent()) {
            state.repairOrderPayments = previousPayments;
            renderRepairOrderPayments();
            scheduleRepairOrderSaveDirtyStateSync();
          }
          return;
        }
        applyRepairOrderToForm(persisted.repairOrder);
        setStatus('Оплата удалена из заказ-наряда и кассы.', false);
      } catch (error) {
        if (!context.isCurrent()) return;
        const resolvedCardId = cardId || String(state.activeCard?.id || state.editingId || '').trim();
        const readContext = resolvedCardId === cardId
          ? context
          : captureRepairOrderMutationContext(request, resolvedCardId);
        const readback = resolvedCardId
          ? await readRepairOrderAfterAmbiguousWrite(readContext)
          : null;
        if (!readContext.isCurrent()) return;
        if (readback) applyRepairOrderCardUpdate(readback, readback.repair_order || {});
        const rows = readback?.repair_order?.payments;
        const matches = (expected) => rows?.length === expected.length && repairOrderPaymentPrefixUnchanged(expected, rows);
        const confirmed = matches(nextPayments);
        const knownUnchanged = matches(previousPayments);
        if (!confirmed && !knownUnchanged) {
          markRepairOrderPaymentVerificationPending(resolvedCardId || cardId);
          state.repairOrderPayments = previousPayments.map((item) => (
            item === selected
              ? { ...item, _saving: false, _uncertain: true }
              : item
          ));
          renderRepairOrderPayments();
          scheduleRepairOrderSaveDirtyStateSync();
        }
        setStatus(
          confirmed
            ? 'Оплата удалена; результат подтвержден повторным чтением.'
            : (knownUnchanged
              ? String(error?.message || 'Не удалось удалить оплату из кассы.')
              : 'РЕЗУЛЬТАТ УДАЛЕНИЯ ОПЛАТЫ НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.'),
          !confirmed,
        );
      } finally {
        finishRepairOrderMutation(mutation);
      }
    }

    async function addRepairOrderPayment() {
      if (state.repairOrderMutationRequest) return;
      if (repairOrderNeedsVerification()) {
        setStatus(repairOrderVerificationMessage(), true);
        return;
      }
      const amount = String(els.repairOrderPaymentAmount?.value || '').trim();
      const parsedAmount = parsePaymentAmount(amount);
      const cashboxId = String(els.repairOrderPaymentCashbox?.value || '').trim();
      if (!parsedAmount) {
        setStatus('Введите сумму оплаты цифрами, например 1 234,56.', true);
        els.repairOrderPaymentAmount?.focus();
        return;
      }
      if (!cashboxId) {
        setStatus('Выберите кассу для оплаты.', true);
        els.repairOrderPaymentCashbox?.focus();
        return;
      }
      const cardId = String(state.activeCard?.id || state.editingId || '').trim();
      const mutation = beginRepairOrderMutation(cardId);
      if (!mutation) return;
      const { request, context } = mutation;
      const previousPayments = (state.activeCard?.repair_order?.payments || []).map((item) => ({ ...item }));
      const selectedCashbox = selectedRepairOrderPaymentCashbox();
      const paymentMethod = repairOrderPaymentMethodFromCashboxName(selectedCashbox?.name || '', 'cash');
      const payment = normalizeRepairOrderPayment(
        {
          id: 'payment-' + Date.now(),
          amount: parsedAmount.amount,
          paid_at: currentRepairOrderDateTime(),
          note: String(els.repairOrderPaymentNote?.value || '').trim(),
          payment_method: paymentMethod,
          actor_name: context.actorName || '',
          cashbox_id: cashboxId,
          cashbox_name: selectedCashbox?.name || '',
        },
        'payment-' + Date.now()
      );
      payment._saving = true;
      state.repairOrderPayments = (state.repairOrderPayments || []).concat([payment]);
      syncRepairOrderPaymentMethodFromPayments();
      renderRepairOrderPayments();
      scheduleRepairOrderSaveDirtyStateSync();
      try {
        const persisted = await persistRepairOrderRecord({ silent: true, request });
        if (!persisted) {
          if (context.isCurrent()) {
            state.repairOrderPayments = (state.repairOrderPayments || []).filter((item) => item.id !== payment.id);
            renderRepairOrderPayments();
            scheduleRepairOrderSaveDirtyStateSync();
          }
          return;
        }
        const responseHasPayment = (persisted.repairOrder?.payments || [])
          .some((item) => String(item?.id || '').trim() === payment.id);
        const readback = await readRepairOrderAfterAmbiguousWrite(context);
        if (!context.isCurrent()) return;
        if (readback) applyRepairOrderCardUpdate(readback, readback.repair_order || {});
        const recordedPayment = (readback?.repair_order?.payments || [])
          .find((item) => String(item?.id || '').trim() === payment.id);
        const prefixUnchanged = repairOrderPaymentPrefixUnchanged(previousPayments, readback?.repair_order?.payments);
        const confirmed = repairOrderNewPaymentRecorded(readback?.repair_order?.payments, payment)
          && prefixUnchanged;
        if (!confirmed) {
          if (!readback || responseHasPayment || recordedPayment || !prefixUnchanged) {
            markRepairOrderPaymentVerificationPending(cardId);
            state.repairOrderPayments = (state.repairOrderPayments || []).map((item) => (
              item.id === payment.id ? { ...item, _saving: false, _uncertain: true } : item
            ));
            renderRepairOrderPayments();
            setStatus('РЕЗУЛЬТАТ ЗАПИСИ ОПЛАТЫ НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.', true);
          } else {
            setStatus('Оплата не записана в заказ-наряд и кассу.', true);
          }
          return;
        }
        if (els.repairOrderPaymentAmount) els.repairOrderPaymentAmount.value = '';
        if (els.repairOrderPaymentNote) els.repairOrderPaymentNote.value = '';
        setStatus('Оплата сохранена в заказ-наряде и кассе; подтверждена повторным чтением.', false);
      } catch (error) {
        if (!context.isCurrent()) return;
        const resolvedCardId = cardId || String(state.activeCard?.id || state.editingId || '').trim();
        const readContext = resolvedCardId === cardId
          ? context
          : captureRepairOrderMutationContext(request, resolvedCardId);
        const readback = resolvedCardId
          ? await readRepairOrderAfterAmbiguousWrite(readContext)
          : null;
        if (!readContext.isCurrent()) return;
        if (readback) applyRepairOrderCardUpdate(readback, readback.repair_order || {});
        const recordedPayment = (readback?.repair_order?.payments || [])
          .find((item) => String(item?.id || '').trim() === payment.id);
        const prefixUnchanged = repairOrderPaymentPrefixUnchanged(previousPayments, readback?.repair_order?.payments);
        const confirmed = repairOrderNewPaymentRecorded(readback?.repair_order?.payments, payment) && prefixUnchanged;
        const knownUnchanged = Boolean(readback) && !recordedPayment && prefixUnchanged;
        if (confirmed) {
          if (els.repairOrderPaymentAmount) els.repairOrderPaymentAmount.value = '';
          if (els.repairOrderPaymentNote) els.repairOrderPaymentNote.value = '';
        }
        if (!readback || (recordedPayment && !confirmed)) {
          markRepairOrderPaymentVerificationPending(resolvedCardId || cardId);
          state.repairOrderPayments = (state.repairOrderPayments || []).map((item) => (
            item.id === payment.id ? { ...item, _saving: false, _uncertain: true } : item
          ));
          renderRepairOrderPayments();
          scheduleRepairOrderSaveDirtyStateSync();
        }
        setStatus(
          confirmed
            ? 'Оплата сохранена; результат подтвержден повторным чтением.'
            : (knownUnchanged
              ? String(error?.message || 'Не удалось записать оплату в кассу.')
              : 'РЕЗУЛЬТАТ ЗАПИСИ ОПЛАТЫ НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.'),
          !confirmed,
        );
      } finally {
        if (finishRepairOrderMutation(mutation)) els.repairOrderPaymentAmount?.focus();
      }
    }

    function handleRepairOrderPaymentsListClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const removeButton = target.closest('[data-remove-repair-order-payment]');
      if (!removeButton) return;
      deleteRepairOrderPayment(removeButton.dataset.removeRepairOrderPayment, removeButton.dataset.paymentTransactionId);
    }

    function handleRepairOrderPaymentsFormChange(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target === els.repairOrderPaymentCashbox) {
        renderRepairOrderPayments();
      }
    }

    function syncRepairOrderStatusUi(status, orderForClose = null) {
      const normalizedStatus = normalizeRepairOrderStatus(status);
      const resolvedOrder = orderForClose ? normalizeRepairOrder(orderForClose) : readRepairOrderFromForm();
      els.repairOrderStatus.textContent = repairOrderStatusLabel(normalizedStatus);
      els.repairOrderStatus.dataset.status = normalizedStatus;
      els.repairOrderCloseButton.textContent = normalizedStatus === 'closed' ? 'ВЕРНУТЬ В РАБОТУ' : 'ЗАКРЫТЬ ЗАКАЗ-НАРЯД';
      syncRepairOrderEditingState({ ...resolvedOrder, status: normalizedStatus });
      syncRepairOrderCloseButtonState({
        ...resolvedOrder,
        status: normalizedStatus,
      });
    }

    function syncRepairOrderEditingState(order) {
      const closed = normalizeRepairOrderStatus(order?.status) === 'closed';
      const savedOrder = state.activeCard?.repair_order;
      const correctionActive = Boolean(order?.correction_active
        || Object.keys(order?.active_correction || {}).length
        || savedOrder?.correction_active
        || Object.keys(savedOrder?.active_correction || {}).length);
      const pending = Boolean(state.repairOrderMutationRequest || state.repairOrderLoading)
        || repairOrderNeedsVerification();
      const busy = pending || state.repairOrderWriteReady === false;
      const paymentVerificationPending = repairOrderPaymentNeedsVerification();
      // Keep a rejected draft accessible for copying, without enabling another write.
      els.repairOrderModal?.querySelectorAll('input, textarea, select').forEach((control) => {
        control.disabled = closed || pending || (busy && !state.repairOrderConflictMessage);
      });
      els.repairOrderPaymentsModal?.querySelectorAll('.repair-order-payments-form input, .repair-order-payments-form select').forEach((control) => {
        control.disabled = busy || closed;
      });
      if (els.repairOrderSaveButton) els.repairOrderSaveButton.disabled = busy || closed;
      if (els.repairOrderAddWorkRowButton) els.repairOrderAddWorkRowButton.disabled = busy || closed;
      if (els.repairOrderAddMaterialRowButton) els.repairOrderAddMaterialRowButton.disabled = busy || closed;
      if (els.repairOrderTagAddButton) els.repairOrderTagAddButton.disabled = busy || closed;
      if (els.repairOrderPaymentAddButton) els.repairOrderPaymentAddButton.disabled = busy || closed || paymentVerificationPending;
      els.repairOrderModal?.querySelectorAll(
        '[data-add-repair-order-row], [data-remove-repair-order-row], [data-edit-repair-order-tag], [data-remove-repair-order-tag], [data-repair-order-work-salary-gear], [data-repair-order-work-salary-reset], [data-repair-order-work-salary-apply]'
      ).forEach((button) => { button.disabled = busy || closed; });
      if (els.repairOrderPaymentsButton) {
        els.repairOrderPaymentsButton.title = correctionActive
          ? 'Во время корректировки можно добавить оплату, но нельзя удалить прежнюю.'
          : '';
      }
      els.repairOrderPaymentsModal?.querySelectorAll('[data-remove-repair-order-payment]').forEach((button) => {
        button.disabled = busy || closed || correctionActive || paymentVerificationPending;
      });
    }

    function applyRepairOrderToForm(order) {
      els.repairOrderSaveWarning?.classList.add('hidden');
      const normalized = repairOrderCardDraft(state.activeCard, order);
      els.repairOrderNumber.textContent = normalized.number || '-';
      els.repairOrderNumber.dataset.value = normalized.number;
      // An order can still be loading when the user returns from printing.
      // Displayed defaults belong to the clean form even before the reply.
      const date = normalized.date || currentRepairOrderDateTime();
      const openedAt = normalized.opened_at || date;
      els.repairOrderDate.value = repairOrderInputDateDisplayValue(date);
      els.repairOrderOpenedAt.value = repairOrderInputDateDisplayValue(openedAt);
      els.repairOrderClosedAt.value = repairOrderInputDateDisplayValue(normalized.closed_at);
      for (const input of [els.repairOrderDate, els.repairOrderOpenedAt]) {
        input.dataset.initialDate = input.value;
        input.setCustomValidity('');
      }
      els.repairOrderClient.value = normalized.client;
      els.repairOrderPhone.value = normalized.phone;
      els.repairOrderVehicle.value = normalized.vehicle;
      els.repairOrderLicensePlate.value = normalized.license_plate;
      els.repairOrderVin.value = normalized.vin;
      els.repairOrderMileage.value = normalized.mileage;
      state.repairOrderPayments = normalizeRepairOrderPayments(normalized.payments, normalized.prepayment, normalized.opened_at || normalized.date);
      syncRepairOrderPaymentMethod(repairOrderPaymentMethodFromPayments(state.repairOrderPayments, normalized.payment_method));
      renderRepairOrderPaymentCashboxOptions('');
      if (els.repairOrderPrepayment) {
        els.repairOrderPrepayment.value = repairOrderNumberToRaw(repairOrderPaymentsTotalValue(state.repairOrderPayments));
      }
      els.repairOrderReason.value = normalized.reason;
      els.repairOrderComment.value = normalized.comment;
      els.repairOrderNote.value = normalized.note;
      state.repairOrderTags = normalizeRepairOrderTags(normalized.tags);
      state.repairOrderTagColor = state.repairOrderTags[0]?.color || 'green';
      renderRepairOrderTags();
      renderRepairOrderPayments({ syncTotals: false });
      renderRepairOrderRows('works', normalized.works, { syncTotals: false });
      renderRepairOrderRows('materials', normalized.materials, { syncTotals: false });
      const heading = repairOrderHeading(normalized.number);
      els.repairOrderModalTitle.innerHTML = repairOrderHeadingHtml(normalized.number);
      els.repairOrderModalTitle.title = heading;
      syncRepairOrderStatusUi(normalized.status, normalized);
      syncRepairOrderTotals();
      rememberRepairOrderModalCleanState({ ...normalized, date, opened_at: openedAt });
    }

    function readRepairOrderFromForm(rows) {
      const paymentMethod = repairOrderPaymentMethodFromPayments(state.repairOrderPayments, 'cash');
      syncRepairOrderPaymentMethod(paymentMethod);
      const payments = (state.repairOrderPayments || []).map((item, index) => normalizeRepairOrderPayment({
        ...item,
      }, item?.id || ('payment-' + (index + 1))));
      return normalizeRepairOrder({
        number: state.activeCard?.repair_order?.number || '',
        date: repairOrderFormDateValue(els.repairOrderDate),
        status: els.repairOrderStatus.dataset.status || 'open',
        opened_at: repairOrderFormDateValue(els.repairOrderOpenedAt),
        closed_at: repairOrderFormDateValue(els.repairOrderClosedAt),
        client: els.repairOrderClient.value,
        phone: els.repairOrderPhone.value,
        vehicle: els.repairOrderVehicle.value,
        license_plate: els.repairOrderLicensePlate.value,
        vin: els.repairOrderVin.value,
        mileage: els.repairOrderMileage.value,
        payment_method: paymentMethod,
        prepayment: repairOrderNumberToRaw(repairOrderPaymentsTotalValue(state.repairOrderPayments)),
        payments,
        reason: els.repairOrderReason.value,
        comment: els.repairOrderComment.value,
        client_information: els.repairOrderComment.value,
        note: els.repairOrderNote.value,
        tags: state.repairOrderTags,
        works: rows?.works ?? readRepairOrderRows('works'),
        materials: rows?.materials ?? readRepairOrderRows('materials'),
      });
    }

    function refreshRepairOrderEntry(card = state.activeCard) {
      const currentCard = card || null;
      const order = repairOrderCardDraft(currentCard, currentCard?.repair_order || {});
      els.repairOrderButton.disabled = false;
      els.repairOrderButton.innerHTML = repairOrderHeadingHtml(order.number);
    }

    async function openRepairOrderModal({ preloadedRepairOrderData = null } = {}) {
      state.repairOrderContextGeneration = (state.repairOrderContextGeneration || 0) + 1;
      const request = {};
      state.repairOrderOpenRequest = request;
      state.repairOrderLoading = true;
      state.repairOrderWriteReady = false;
      state.repairOrderConflictMessage = '';
      const editingContext = captureCardEditingContext();
      let order = repairOrderCardDraft(state.activeCard, preloadedRepairOrderData?.card?.repair_order || state.activeCard?.repair_order || {});
      const cardId = String(state.activeCard?.id || state.editingId || '').trim();
      const actorName = state.actor;
      const isCurrent = () => state.repairOrderOpenRequest === request
        && editingContext()
        && (!cardId || String(state.activeCard?.id || state.editingId || '').trim() === cardId);
      if (!state.repairOrderParentLayer && els.cardModal.classList.contains('is-open')) {
        state.repairOrderParentLayer = 'card';
      }
      pushModal('repair-order', els.repairOrderModal, { parentKey: state.repairOrderParentLayer || '' });
      applyRepairOrderToForm(order);
      try {
        const employeesRequest = loadEmployeesReference({ referencesOnly: true });
        const repairOrderRequest = preloadedRepairOrderData
          ? Promise.resolve(preloadedRepairOrderData)
          : cardId
          ? api('/api/get_repair_order', {
            method: 'POST',
            body: {
              card_id: cardId,
              actor_name: actorName,
              source: 'ui',
              create_if_missing: true,
            },
          })
          : Promise.resolve(null);

        const [employeesResult, repairOrderResult] = await Promise.allSettled([employeesRequest, repairOrderRequest]);
        if (!isCurrent()) return;
        if (employeesResult.status === 'rejected' && employeesResult.reason) {
          setStatus(employeesResult.reason.message || String(employeesResult.reason), true);
        }
        if (cardId) {
          if (repairOrderResult.status !== 'fulfilled' || !repairOrderResult.value) {
            const error = repairOrderResult.status === 'rejected' ? repairOrderResult.reason : new Error('Не удалось загрузить заказ-наряд.');
            setStatus(error.message || String(error), true);
            return;
          }
          const data = repairOrderResult.value;
          if (!repairOrderOpenResponseValid(data, cardId)) {
            setStatus('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ ЗАКАЗ-НАРЯД И КАРТОЧКУ.', true);
            return;
          }
          const updatedCard = repairOrderResponseCard(data, order);
          state.repairOrderWriteReady = true;
          clearRepairOrderVerificationPending(cardId);
          order = applyRepairOrderCardUpdate(updatedCard, data.card.repair_order);
          // Opening an order can advance the displayed card's revision.
          if (!state.cardFormStale && state.unreadSeenDeferredTimers.has(cardId)) {
            deferCardSeen(cardId, { force: true, expectedUpdatedAt: updatedCard.updated_at });
          }
        } else {
          state.repairOrderWriteReady = true;
          applyRepairOrderToForm(order);
        }
      } finally {
        if (state.repairOrderOpenRequest === request) {
          const current = isCurrent();
          state.repairOrderOpenRequest = null;
          state.repairOrderLoading = false;
          if (current) {
            syncRepairOrderEditingState(order);
            syncRepairOrderCloseButtonState(order);
          }
        }
      }
    }

    function closeRepairOrderModal() {
      if (state.repairOrderMutationRequest || state.inventoryMaterialSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ.', false);
        return false;
      }
      if ((repairOrderModalHasUnsavedChanges() || repairOrderPaymentHasDraft())
          && !window.confirm('Отменить несохранённые изменения заказ-наряда и оплаты?')) return false;
      state.repairOrderContextGeneration = (state.repairOrderContextGeneration || 0) + 1;
      state.repairOrderMutationRequest = null;
      state.repairOrderOpenRequest = null;
      state.repairOrderPaymentCashboxesRequest = null;
      state.repairOrderLoading = false;
      state.repairOrderWriteReady = false;
      state.repairOrderConflictMessage = '';
      state.repairOrderSaveInFlight = false;
      state.repairOrderSavePromise = null;
      if (state.inventoryRequests) state.inventoryRequests.material = null;
      state.inventoryMaterialSaving = false;
      const parentLayer = String(state.repairOrderParentLayer || '').trim();
      closeRepairOrderWorkSalaryPopover();
      closeRepairOrderPaymentsModal({ discardConfirmed: true });
      popModal('repair-order');
      state.repairOrderParentLayer = '';
      syncRepairOrderSaveDirtyState();
      if (parentLayer === 'repair-orders') {
        resetCardModalState();
      }
      return true;
    }

    async function addRepairOrderRow(section) {
      const isCurrent = captureCardEditingContext();
      if (section === 'materials') {
        await loadEmployeesReference({ referencesOnly: true });
      }
      if (!isCurrent()) return;
      const body = repairOrderRowsBody(section);
      const rowIndex = body.querySelectorAll('tr[data-repair-order-row]').length;
      const defaults = section === 'materials' ? operatorDefaultMaterialExecutor() : {};
      body.insertAdjacentHTML('beforeend', repairOrderRowHtml(section, emptyRepairOrderRow(defaults), rowIndex));
      syncRepairOrderTotals();
      scheduleRepairOrderSaveDirtyStateSync();
      body.querySelector('tr:last-child input')?.focus();
    }

    function removeRepairOrderRow(section, rowIndex) {
      const rows = ensureRepairOrderRows(readRepairOrderRows(section));
      if (rowIndex >= 0 && rowIndex < rows.length) rows.splice(rowIndex, 1);
      renderRepairOrderRows(section, rows);
      scheduleRepairOrderSaveDirtyStateSync();
    }

    function repairOrdersModalIsOpen() {
      return Boolean(els.repairOrdersModal?.classList.contains('is-open'));
    }

    function invalidateRepairOrdersListCache() {
      invalidateRepairOrdersRequests();
      if (state.repairOrdersLoadTimer) {
        window.clearTimeout(state.repairOrdersLoadTimer);
        state.repairOrdersLoadTimer = null;
      }
      setRepairOrdersSearchLoading(false);
      state.repairOrdersItems = [];
      state.repairOrdersMetaState = null;
    }

    async function refreshRepairOrdersListAfterMutation() {
      if (repairOrdersModalIsOpen()) {
        await loadRepairOrders(false);
        return;
      }
      if (state.mobileLite && state.mobileView === 'repair-orders') {
        loadRepairOrders(false, { silentError: true });
        return;
      }
      invalidateRepairOrdersListCache();
    }

    async function writeRepairOrderDraft(context, body) {
      try {
        // Use the core timed write directly. The lazy module proxy can handle
        // a rejected request itself before the editor sees the HTTP conflict.
        const data = await mobileCardWrite('/api/update_repair_order', body);
        if (!context.isCurrent()) return null;
        if (!repairOrderUpdateResponseValid(data, context.cardId, context.expectedUpdatedAt)) {
          throw new Error('Заказ-наряд не подтверждён.');
        }
        return data;
      } catch (error) {
        if (!context.isCurrent()) return null;
        const rejected = error?.status >= 400 && error.status < 500
          && ![408, 429].includes(error.status) && error.code !== 'invalid_json';
        if (!rejected) {
          markRepairOrderWriteVerificationPending(context.cardId);
          throw new Error('Сохранение не подтверждено. Скопируйте правки и откройте наряд заново для проверки.');
        }
        throw error;
      }
    }

    async function persistRepairOrderRecord({ statusMessage = '', silent = false, request = null, editorSave = false } = {}) {
      const workspace = captureRepairOrderMutationContext(request);
      const cardId = await requireRepairOrderCardId();
      if (!cardId || !workspace.isCurrent()) return null;
      const context = captureRepairOrderMutationContext(request, cardId);
      const repairOrder = readRepairOrderFromForm();
      const repairOrderPatch = { ...repairOrder };
      delete repairOrderPatch.status;
      delete repairOrderPatch.closed_at;
      delete repairOrderPatch.active_correction;
      delete repairOrderPatch.correction_active;
      repairOrderPatch.payments = repairOrderPaymentsForSave(
        repairOrderPatch.payments, state.activeCard?.repair_order
      );
      const body = {
        card_id: cardId,
        actor_name: context.actorName,
        source: 'ui',
        expected_updated_at: context.expectedUpdatedAt,
        repair_order: repairOrderPatch,
      };
      const data = editorSave
        ? await writeRepairOrderDraft(context, body)
        : await api('/api/update_repair_order', { method: 'POST', body });
      if (!context.isCurrent()) return null;
      if (!editorSave && !repairOrderUpdateResponseValid(data, cardId, context.expectedUpdatedAt)) {
        throw new Error('Заказ-наряд не подтверждён.');
      }
      const updatedCard = data.card;
      const nextOrder = applyRepairOrderCardUpdate(updatedCard, data.repair_order);
      if (editorSave && repairOrdersModalIsOpen()) {
        // The editor has the committed revision. The list replaces stale rows with
        // a loading state immediately and only applies its latest viewer request.
        void loadRepairOrders(false, { silentError: true });
      } else {
        await refreshRepairOrdersListAfterMutation();
      }
      if (!context.isCurrent()) return null;
      await refreshCashboxesAfterMoneyMutation({ deferDetail: true });
      if (!context.isCurrent()) return null;
      if (!silent && statusMessage) setStatus(statusMessage, false);
      return { cardId, repairOrder: nextOrder, card: updatedCard, data, context };
    }

    saveRepairOrder = async function(printAfter = false) {
      const mutation = beginRepairOrderMutation();
      if (!mutation) return state.repairOrderSavePromise || false;
      const { request, context: workspace } = mutation;
      if (els.repairOrderSaveButton) els.repairOrderSaveButton.disabled = true;
      syncRepairOrderSaveDirtyState();
      const savePromise = perfMeasureAsync('saveRepairOrder', async () => {
        try {
          const persisted = await persistRepairOrderRecord({ statusMessage: 'Заказ-наряд сохранён.', request, editorSave: true });
          if (!persisted) return false;
          if (printAfter) setStatus('Печать будет добавлена позже. Заказ-наряд сохранён.', false);
          return true;
        } catch (error) {
          if (workspace.isCurrent()) {
            const conflict = error.status === 409 && error.code === 'card_update_conflict';
            const message = conflict
              ? REPAIR_ORDER_CONFLICT_MESSAGE
              : error.message;
            if (conflict) {
              state.repairOrderWriteReady = false;
              state.repairOrderConflictMessage = message;
              state.fullCardCache?.delete(state.activeCard?.id || state.editingId);
            }
            if (els.repairOrderSaveWarning && (conflict || repairOrderWriteNeedsVerification())) {
              els.repairOrderSaveWarning.textContent = message;
              els.repairOrderSaveWarning.classList.remove('hidden');
            }
            setStatus(message, true);
          }
          return false;
        } finally {
          finishRepairOrderMutation(mutation);
        }
      });
      state.repairOrderSavePromise = savePromise;
      return savePromise;
    };

    async function toggleRepairOrderStatus() {
      const currentOrder = readRepairOrderFromForm();
      const currentStatus = currentOrder.status;
      const cardId = String(state.activeCard?.id || state.editingId || '').trim();
      const mutation = beginRepairOrderMutation(cardId, { validateDates: currentStatus !== 'closed' });
      if (!mutation) return;
      const { request, context } = mutation;
      try {
        if (currentStatus === 'closed') {
          const reopened = await requestRepairOrderReopen(context);
          if (!context.isCurrent() || !reopened) return;
          applyRepairOrderCardUpdate(reopened.card, reopened.card.repair_order);
          await refreshRepairOrdersListAfterMutation();
          if (context.isCurrent()) setStatus(reopened.message, false);
          return;
        }
        const persisted = await persistRepairOrderRecord({ silent: true, request });
        if (!persisted) return;
        const nextStatus = 'closed';
        if (nextStatus === 'closed' && !repairOrderIsFullyPaid(currentOrder)) {
          setStatus(repairOrderCloseBlockedMessage(), true);
          return;
        }
        els.repairOrderCloseButton.disabled = true;
        let statusError = null;
        let updatedCard = null;
        try {
          const data = await api('/api/set_repair_order_status', {
            method: 'POST',
            body: {
              card_id: persisted.cardId,
              status: nextStatus,
              expected_updated_at: persisted.card?.updated_at || '',
              idempotency_key: 'ui-close-' + persisted.cardId + '-' + Date.now(),
              actor_name: persisted.context.actorName,
              source: 'ui',
            },
          });
          if (!persisted.context.isCurrent()) return;
          updatedCard = repairOrderCardFromResponse(data, persisted.card, persisted.cardId, nextStatus);
        } catch (error) {
          if (!persisted.context.isCurrent()) return;
          statusError = error;
          updatedCard = await readRepairOrderAfterAmbiguousWrite(
            persisted.context, nextStatus, persisted.card.updated_at
          );
          if (!persisted.context.isCurrent()) return;
        }
        if (updatedCard) applyRepairOrderCardUpdate(updatedCard, updatedCard.repair_order || persisted.repairOrder);
        await refreshRepairOrdersListAfterMutation();
        if (!persisted.context.isCurrent()) return;
        const statusConfirmed = Boolean(updatedCard)
          && normalizeRepairOrderStatus(updatedCard.repair_order?.status) === nextStatus;
        if (statusError && !updatedCard) {
          markRepairOrderWriteVerificationPending(persisted.cardId);
          setStatus('ПОЛЯ ЗАКАЗ-НАРЯДА СОХРАНЕНЫ, НО РЕЗУЛЬТАТ ЗАКРЫТИЯ НЕ ОПРЕДЕЛЕН. НЕ ПОВТОРЯЙТЕ ОПЕРАЦИЮ; ЗАКРОЙТЕ И ОТКРОЙТЕ КАРТОЧКУ.', true);
        } else if (statusError && !statusConfirmed) {
          setStatus('Поля заказ-наряда сохранены, но закрытие не подтверждено: ' + statusError.message, true);
        } else if (statusError) {
          setStatus('Заказ-наряд закрыт; результат подтвержден повторным чтением.', false);
        } else {
          setStatus('Заказ-наряд закрыт.', false);
        }
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        finishRepairOrderMutation(mutation);
      }
    }

    function columnLabelById(columnId) {
      const found = (state.snapshot?.columns || []).find((column) => column.id === columnId);
      return found?.label || String(columnId || '—');
    }

    function renderCardCleanupIndicator() {
      if (!(els.cardAgentButton instanceof HTMLElement)) return;
      const currentState = String(state.cardCleanupState || 'idle').trim().toLowerCase();
      const uiState = currentState === 'running'
        ? 'busy'
        : (currentState === 'error' ? 'error' : (state.activeCard?.id ? 'online' : 'idle'));
      let title = 'Индикатор карточки';
      if (currentState === 'running') {
        title = 'Индикатор карточки · выполняется';
      } else if (currentState === 'error') {
        title = state.cardCleanupError
          ? 'Индикатор карточки · ошибка: ' + String(state.cardCleanupError || '').trim()
          : 'Индикатор карточки · ошибка';
      } else if (state.activeCard?.id) {
        title = 'Индикатор карточки · готово';
      }
      els.cardAgentButton.dataset.state = uiState;
      els.cardAgentButton.title = title;
      els.cardAgentButton.setAttribute('aria-label', title);
      els.cardAgentButton.disabled = currentState === 'running' || !state.activeCard?.id;
    }

    function stopCardCleanupPolling() {
      if (state.cardCleanupPollTimer) {
        window.clearTimeout(state.cardCleanupPollTimer);
        state.cardCleanupPollTimer = null;
      }
    }

    function scheduleCardCleanupPolling(delay = 1500, context = state.agentTaskContext) {
      stopCardCleanupPolling();
      if (!state.agentTaskId || !context?.isCurrent()) return;
      state.cardCleanupPollTimer = window.setTimeout(() => refreshCardCleanupState(context), delay);
    }

    async function refreshCardCleanupState(context = state.agentTaskContext) {
      stopCardCleanupPolling();
      if (!context?.isCurrent()) return;
      const cardId = context.cardId;
      const taskId = String(state.agentTaskId || '').trim();
      if (!cardId || !taskId) {
        state.cardCleanupState = cardId ? 'idle' : 'idle';
        renderCardCleanupIndicator();
        return;
      }
      try {
        const data = await api('/api/agent_tasks?limit=20');
        if (!context.isCurrent()) return;
        const tasks = Array.isArray(data?.tasks) ? data.tasks : [];
        const task = tasks.find((item) => String(item?.id || '').trim() === taskId) || null;
        if (!task) {
          state.cardCleanupState = 'running';
          renderCardCleanupIndicator();
          scheduleCardCleanupPolling(2500, context);
          return;
        }
        const status = String(task.status || '').trim().toLowerCase();
        if (status === 'pending' || status === 'running') {
          state.cardCleanupState = 'running';
          renderCardCleanupIndicator();
          scheduleCardCleanupPolling(1500, context);
          return;
        }
        if (status === 'completed') {
          await syncAgentTaskEffects(task, context);
          if (!context.isCurrent()) return;
          state.cardCleanupState = 'idle';
          renderCardCleanupIndicator();
          state.agentTaskId = '';
          state.agentTaskContext = null;
          finishCardScopedRequest(context);
          return;
        }
        state.cardCleanupState = 'error';
        state.cardCleanupError = task.error || task.result || task.summary || 'AI-обогащение завершилось с ошибкой.';
        renderCardCleanupIndicator();
        state.agentTaskId = '';
        state.agentTaskContext = null;
        finishCardScopedRequest(context);
      } catch (error) {
        if (!context.isCurrent()) return;
        state.cardCleanupState = 'error';
        state.cardCleanupError = error.message;
        renderCardCleanupIndicator();
        scheduleCardCleanupPolling(6000, context);
      }
    }

    function applyCardModalState(card, { cardIsFull = true } = {}) {
      const perfToken = perfStart('hydrateCard');
      state.vehicleSelectedNameBaseline = null;
      const currentCard = card || null;
      const nextCardId = String(currentCard?.id || '').trim();
      const previousCardId = String(state.activeCard?.id || '').trim();
      state.activeCard = currentCard;
      state.activeCardIsFull = Boolean(cardIsFull || !nextCardId);
      state.editingId = currentCard?.id || null;
      state.cardTimerState = cardTimerState(currentCard, { isNew: !currentCard?.id });
      state.cardTimerSaving = false;
      state.cardCreateColumnId = currentCard?.id ? '' : String(currentCard?.column || state.snapshot?.columns?.[0]?.id || 'inbox').trim();
      state.cardJournalLoadedFor = '';
      state.cardJournalLimit = CARD_JOURNAL_INITIAL_LIMIT;
      state.cardFilesRenderedFor = '';
      state.pendingCardClientId = currentCard?.client_id || '';
      state.pendingCardClientVehicleId = currentCard?.client_vehicle_id || '';
      state.pendingCreateClientVehicleFromCard = false;
      renderCardLinkWarning(currentCard);
      state.cardFormStale = false;
      els.cardSaveConflict?.classList.add('hidden');
      state.draftTags = normalizeDraftTags(currentCard?.tag_items || currentCard?.tags || []);
      state.draftTagColor = 'green';
      const modalHeading = currentCard?.id ? cardModalHeading(currentCard) : 'Новая карточка';
      els.cardModalTitle.textContent = limitCardModalHeading(modalHeading);
      els.cardModalTitle.title = modalHeading;
      els.cardVehicle.value = currentCard?.vehicle || '';
      els.cardTitle.value = currentCard?.title || '';
      const parts = secondsToParts(currentCard?.deadline_total_seconds ?? 86400);
      els.signalDays.value = parts.days;
      els.signalHours.value = parts.hours;
      renderSignalPreview();
      syncCardArchiveAction(currentCard);
      els.restoreAction.classList.toggle('hidden', !currentCard?.id || !currentCard.archived);
      applyVehicleProfileToForm(currentCard?.vehicle_profile || emptyVehicleProfile());
      if (!nextCardId || nextCardId !== previousCardId || currentCard?.client_id) hideClientSuggestions();
      if (nextCardId && !currentCard?.client_id) scheduleClientSuggestionsForCard();
      refreshRepairOrderEntry(currentCard);
      renderColorTags();
      renderLogs([]);
      setCardDescriptionValue(currentCard?.description);
      if (!currentCard?.id) {
        renderFiles(currentCard);
      } else if (state.currentTab === 'files') {
        renderActiveCardFiles();
      } else {
        renderCardFilesPlaceholder(currentCard, 'ФАЙЛЫ ЗАГРУЗЯТСЯ ПРИ ОТКРЫТИИ ВКЛАДКИ.');
      }
      if (state.currentTab === 'journal') loadActiveCardTab('journal');
      if (state.cardCleanupState !== 'error') {
        state.cardCleanupState = 'idle';
        state.cardCleanupError = '';
      }
      if (!String(state.agentTaskId || '').trim()) stopCardCleanupPolling();
      renderCardCleanupIndicator();
      if (els.cardModal?.classList.contains('is-open')) {
        requestAnimationFrame(() => syncCardDescriptionHeight());
      }
      rememberCardModalCleanState();
      syncCardSaveDirtyState();
      perfEnd(perfToken, { card_id: nextCardId, full: state.activeCardIsFull, description_loading: false });
    }

    function resetCardModalState() {
      // A live caret inside a hidden editor slows focus and hit testing across the board.
      const selection = window.getSelection?.();
      if (selection?.rangeCount === 1 && descriptionSelectionRange()) selection.removeAllRanges();
      const shell = state.cardOpeningShell;
      if (shell && state.cardFetchInFlight.get(shell.cardId) === shell.request) state.cardFetchInFlight.delete(shell.cardId);
      state.cardOpeningShell = null;
      if (els.cardModal?.dataset) delete els.cardModal.dataset.cardLoading;
      els.cardModal?.classList?.remove('card-parent-employees');
      state.cardEditingGeneration = (state.cardEditingGeneration || 0) + 1;
      state.cardSaveRequest = null;
      state.cardFilesMutationRequest = null;
      state.cardFileUploadCheckpoint = null;
      state.archiveMutationRequest = null;
      state.repairOrderMutationRequest = null;
      state.repairOrderOpenRequest = null;
      state.repairOrderPaymentCashboxesRequest = null;
      state.repairOrderLoading = false;
      state.repairOrderWriteReady = false;
      state.repairOrderConflictMessage = '';
      state.repairOrderSaveInFlight = false;
      state.repairOrderSavePromise = null;
      state.activeCard = null;
      state.activeCardIsFull = false;
      state.editingId = null;
      state.cardCreateColumnId = '';
      state.cardSaveInFlight = false;
      state.cardSavePromise = null;
      state.cardPersistCheckpoint = null;
      setCardSaveInteractionLocked(false);
      state.cardInitialPayloadKey = '';
      state.cardFormStale = false;
      state.cardDescriptionLoading = false;
      state.cardDescriptionBaseline = null;
      state.cardJournalLoadedFor = '';
      state.cardJournalRequest = null;
      state.cardJournalLimit = CARD_JOURNAL_INITIAL_LIMIT;
      state.cardFilesRenderedFor = '';
      clearCardOpenSideEffectTimer();
      state.vehicleProfileDraft = null;
      state.vehicleSelectedNameBaseline = null;
      state.pendingCardClientId = '';
      state.pendingCardClientVehicleId = '';
      state.pendingCreateClientVehicleFromCard = false;
      state.cardClientCreateSaving = false;
      state.cardClientCreateCheckpoint = null;
      setCardClientCreateSaving(false);
      hideClientSuggestions();
      state.draftTags = [];
      state.draftTagColor = 'green';
      state.cardTimerState = 'inactive';
      state.cardTimerSaving = false;
      state.cardCleanupState = 'idle';
      state.cardCleanupError = '';
      state.cardEnrichmentRequest = null;
      state.agentTaskContext = null;
      state.agentTaskId = '';
      state.agentSyncedTaskId = '';
      state.cardClientMutationRequest = null;
      state.cardTimerRequest = null;
      stopCardCleanupPolling();
      refreshRepairOrderEntry(null);
      syncCardSaveDirtyState();
      els.fileInput.value = '';
      clearFilePreview({ sync: false });
      syncFileDropzone(null);
      syncFilePreview(null);
      renderCardCleanupIndicator();
    }

    // @include card_save_state.js

    function formatIndicatorLabel(value) {
      return ({ green: 'зелёный', yellow: 'жёлтый', red: 'красный' }[String(value || '').toLowerCase()] || String(value || '—'));
    }

    function formatBytes(value) {
      const size = finiteNonNegativeNumber(value);
      if (size >= 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + ' МБ';
      if (size >= 1024) return Math.round(size / 1024) + ' КБ';
      return size + ' Б';
    }

    function describeValue(value, key = '') {
      if (Array.isArray(value)) return value.length ? value.join(', ') : '—';
      if (value === null || value === undefined || value === '') return '—';
      if (String(key).includes('column')) return columnLabelById(value);
      if (String(key).includes('indicator')) return formatIndicatorLabel(value);
      if (String(key).includes('size_bytes')) return formatBytes(value);
      if (String(key).includes('total_seconds')) return durationToFull(value);
      if (String(key).includes('timestamp')) return formatDate(value);
      return String(value).replace(/\s+/g, ' ').trim();
    }

    function formatLogDetails(event) {
      const details = event.details || {};
      const lines = [];
      const push = (label, value, kind = '', { showEmpty = false } = {}) => {
        const text = describeValue(value, kind || label);
        if (!showEmpty && (text === '—' || text === '')) return;
        lines.push(label + ' ' + text);
      };

      if (event.action === 'card_created') {
        if (details.vehicle) push('машина', details.vehicle);
        if (details.column) push('столбец', details.column);
        if (details.tags) push('метки', details.tags);
        if (details.deadline_total_seconds !== undefined) push('сигнал', details.deadline_total_seconds, 'deadline_total_seconds');
      } else if (event.action === 'card_moved') {
        if (details.before_column) push('из', details.before_column);
        if (details.after_column) push('в', details.after_column);
      } else if (event.action === 'card_archived' || event.action === 'card_restored') {
        if (details.column) push('столбец', details.column);
      } else if (event.action === 'vehicle_changed') {
        push('автомобиль', details.after, '', { showEmpty: true });
      } else if (event.action === 'title_changed' || event.action === 'description_changed') {
        push(event.action === 'description_changed' ? 'описание' : 'заголовок', details.after, '', { showEmpty: true });
      } else if (event.action === 'signal_changed') {
        push('сигнал', details.after_total_seconds, 'after_total_seconds', { showEmpty: true });
      } else if (event.action === 'signal_indicator_changed') {
        push('индикатор', details.after_indicator, 'after_indicator', { showEmpty: true });
        if (details.deadline_total_seconds !== undefined) push('сигнал', details.deadline_total_seconds, 'deadline_total_seconds');
      } else if (event.action === 'attachment_added' || event.action === 'attachment_removed') {
        if (details.file_name) push('файл', details.file_name);
        if (details.size_bytes !== undefined) push('размер', details.size_bytes, 'size_bytes');
      } else if (event.action === 'tag_added' || event.action === 'tag_removed') {
        if (details.tag) push('метка', details.tag);
      } else if (event.action === 'tags_changed') {
        push('метки', details.after, '', { showEmpty: true });
      } else {
        Object.entries(details).forEach(([key, value]) => push(key.replace(/_/g, ' '), value));
      }

      return lines.join(' | ');
    }

    function buildCardJournalFallbackText(events) {
      const list = Array.isArray(events) ? events : [];
      if (!list.length) return 'ЗАПИСЕЙ НЕТ.';
      return list.map((event) => {
        const head = [
          formatDate(event.timestamp),
          event.actor_name || 'СИСТЕМА',
          event.message || 'Событие',
        ].filter(Boolean).join(' | ');
        const details = formatLogDetails(event);
        return details ? head + '\n  ' + details : head;
      }).join('\n\n');
    }

    function renderColorTags() {
      const manualTagCount = cardManualTagCount();
      const atLimit = manualTagCount >= CARD_TAG_LIMIT;
      renderTagColorPicker();
      els.tagList.innerHTML = state.draftTags.length
        ? state.draftTags.map((tag) => '<button class="tag" data-tag-color="' + escapeHtml(tag.color) + '" data-remove-tag="' + escapeHtml(tag.label) + '"><span class="tag__dot"></span>' + escapeHtml(tag.label) + ' ?</button>').join('')
        : '<div class="tag tag--muted">МЕТОК НЕТ</div>';
      if (els.tagMeta) {
        els.tagMeta.textContent = manualTagCount + ' / ' + CARD_TAG_LIMIT;
        els.tagMeta.dataset.limitState = atLimit ? 'full' : 'open';
      }
      els.tagInput.disabled = atLimit;
      els.tagInput.placeholder = atLimit ? 'ЛИМИТ 3 / 3' : 'ЖДЁМ';
      els.tagAddButton.disabled = atLimit;
      els.tagSuggestions.innerHTML = SUGGESTED_TAGS.map((tag) => {
        const active = state.draftTags.some((item) => item.label === tag.label);
        const disabled = atLimit && !active;
        const activeClass = active ? ' is-active' : '';
        const disabledClass = disabled ? ' is-disabled' : '';
        const disabledAttr = disabled ? ' disabled' : '';
        return '<button class="tag-suggestion' + activeClass + disabledClass + '" data-tag-color="' + escapeHtml(tag.color || 'green') + '" data-suggest-tag="' + escapeHtml(tag.label) + '" data-suggest-color="' + escapeHtml(tag.color || 'green') + '"' + disabledAttr + '>' + escapeHtml(tag.label) + '</button>';
      }).join('');
    }

    function syncFileDropzone(card = state.activeCard) {
      const hasSavedCard = Boolean(card?.id || state.editingId);
      const busy = Boolean(state.cardFilesMutationRequest || state.cardSaveInFlight);
      const canUpload = hasSavedCard && !busy;
      els.fileDropzone.classList.toggle('is-disabled', !canUpload);
      els.fileDropzone.classList.remove('is-active');
      els.fileDropzone.setAttribute('aria-disabled', canUpload ? 'false' : 'true');
      els.fileDropzone.setAttribute('contenteditable', canUpload ? 'plaintext-only' : 'false');
      els.fileDropzone.dataset.title = canUpload
        ? 'ПЕРЕНЕСИТЕ ИЛИ ВСТАВЬТЕ ФАЙЛ'
        : (hasSavedCard ? 'ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ' : 'СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ');
      els.fileDropzone.dataset.hint = canUpload
        ? 'Ctrl+V, правый клик -> Вставить, drag-and-drop или клик для выбора. PNG, JPG, JPEG, WEBP, GIF, TXT, PDF, Word, Excel.'
        : (hasSavedCard ? 'Файлы и карточка изменяются последовательно.' : 'Без сохранённой карточки вложения не принимаются.');
      els.fileDropzone.textContent = '';
    }

    function syncCardFilesMutationState() {
      const busy = Boolean(state.cardFilesMutationRequest);
      if (els.saveCardButton) {
        els.saveCardButton.disabled = busy || state.cardSaveInFlight || state.cardDescriptionLoading;
      }
      if (els.uploadButton) els.uploadButton.disabled = busy || state.cardSaveInFlight || !state.editingId;
      if (els.fileInput) els.fileInput.disabled = busy || state.cardSaveInFlight || !state.editingId;
      els.fileList?.querySelectorAll('[data-remove-file]').forEach((button) => {
        button.disabled = busy || state.cardSaveInFlight;
      });
      syncFileDropzone(state.activeCard);
      syncCardArchiveAction(state.activeCard);
    }

    function beginCardFilesMutation({ attachmentId = '' } = {}) {
      if (state.cardFilesMutationRequest || state.cardSaveInFlight) return null;
      const cardId = String(state.editingId || '').trim();
      if (!cardId) return null;
      const request = {};
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const cardEditingGeneration = state.cardEditingGeneration || 0;
      const cardHydrationSeq = state.cardHydrationSeq;
      state.cardFilesMutationRequest = request;
      const ownsRequest = () => state.cardFilesMutationRequest === request
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken;
      const context = {
        request,
        actorName: state.actor,
        cardId,
        attachmentId: String(attachmentId || '').trim(),
        inputValue: String(els.fileInput?.value || ''),
        ownsRequest,
        isCurrent: () => ownsRequest()
          && (state.cardEditingGeneration || 0) === cardEditingGeneration
          && state.cardHydrationSeq === cardHydrationSeq
          && String(state.editingId || '').trim() === cardId
          && String(state.activeCard?.id || '').trim() === cardId,
      };
      syncCardFilesMutationState();
      return context;
    }

    function finishCardFilesMutation(context) {
      if (!context?.ownsRequest()) return false;
      state.cardFilesMutationRequest = null;
      syncCardFilesMutationState();
      return true;
    }

    function attachmentDownloadPath(cardId, attachmentId) {
      return '/api/attachment?card_id=' + encodeURIComponent(String(cardId || '').trim()) + '&attachment_id=' + encodeURIComponent(String(attachmentId || '').trim());
    }

    function findCardAttachment(card, attachmentId) {
      const attachments = Array.isArray(card?.attachments) ? card.attachments : [];
      const targetId = String(attachmentId || '').trim();
      if (!targetId) return null;
      return attachments.find((item) => String(item?.id || '').trim() === targetId && !item?.removed) || null;
    }

    function attachmentRemovalConfirmed(card, attachmentId) {
      const matches = Array.isArray(card?.attachments) ? card.attachments.filter((item) => item?.id === attachmentId) : [];
      return matches.length === 1 && matches[0].removed === true;
    }

    function attachmentRemovalRejected(error) {
      return (error?.status === 400 && error.code === 'validation_error')
        || (error?.status === 404 && error.code === 'not_found')
        || (error?.status === 409 && ['archived_card', 'state_write_conflict'].includes(error.code));
    }

    function attachmentExistsOnDisk(attachment) {
      if (!attachment || typeof attachment !== 'object' || attachment.removed) return false;
      return attachment.exists_on_disk !== false;
    }

    function attachmentIsPreviewable(attachment) {
      if (!attachment || typeof attachment !== 'object' || attachment.removed) return false;
      if (!attachmentExistsOnDisk(attachment)) return false;
      const mimeType = normalizeAttachmentMimeType(attachment.mime_type || attachment.type || '');
      if (mimeType.startsWith('image/')) return true;
      return ATTACHMENT_PREVIEWABLE_EXTENSIONS.has(attachmentExtension(attachment.file_name || attachment.name || ''));
    }

    function renderAttachmentThumbnailHtml(attachment, downloadUrl) {
      if (!attachmentExistsOnDisk(attachment)) {
        return '<div class="file-row__thumb"><div class="file-row__thumb-fallback">ФАЙЛ<br>НЕ НАЙДЕН</div></div>';
      }
      if (!attachmentIsPreviewable(attachment)) {
        return '<div class="file-row__thumb"><div class="file-row__thumb-fallback">ФАЙЛ</div></div>';
      }
      const fileName = String(attachment?.file_name || attachment?.name || 'Вложение').trim() || 'Вложение';
      const previewUrl = withAccessToken(downloadUrl);
      return '<div class="file-row__thumb"><button class="file-row__thumb-button" type="button" data-preview-file="' + escapeHtml(attachment.id) + '" title="Открыть просмотр: ' + escapeHtml(fileName) + '"><img class="file-row__thumb-image" src="' + escapeHtml(previewUrl) + '" alt="Миниатюра файла ' + escapeHtml(fileName) + '" loading="lazy" decoding="async"></button></div>';
    }

    function revokeFilePreviewObjectUrl() {
      const objectUrl = String(state.filePreview?.objectUrl || '').trim();
      if (!objectUrl) return;
      try {
        URL.revokeObjectURL(objectUrl);
      } catch (_) {
        return;
      }
    }

    function clearFilePreview({ sync = true } = {}) {
      revokeFilePreviewObjectUrl();
      state.filePreview = {
        attachmentId: '',
        fileName: '',
        objectUrl: '',
        loading: false,
        error: '',
      };
      if (sync) syncFilePreview();
    }

    function syncFilePreview(card = state.activeCard) {
      if (!els.filePreviewPanel || !els.filePreviewTitle || !els.filePreviewMeta || !els.filePreviewStatus || !els.filePreviewImage) return;
      const preview = state.filePreview && typeof state.filePreview === 'object'
        ? state.filePreview
        : { attachmentId: '', fileName: '', objectUrl: '', loading: false, error: '' };
      const attachment = findCardAttachment(card, preview.attachmentId);
      if (preview.attachmentId && (!attachment || !attachmentIsPreviewable(attachment))) {
        clearFilePreview();
        return;
      }
      const isVisible = Boolean(preview.loading || preview.objectUrl || preview.error);
      els.filePreviewPanel.classList.toggle('hidden', !isVisible);
      document.body.classList.toggle('is-file-preview-open', isVisible);
      if (!isVisible) {
        els.filePreviewTitle.textContent = 'ПРОСМОТР';
        els.filePreviewMeta.textContent = '';
        els.filePreviewStatus.textContent = '';
        els.filePreviewStatus.dataset.state = 'idle';
        els.filePreviewImage.hidden = true;
        els.filePreviewImage.removeAttribute('src');
        els.filePreviewImage.alt = 'Предпросмотр вложения';
        return;
      }
      const fileName = String(attachment?.file_name || preview.fileName || 'Вложение').trim() || 'Вложение';
      const metaParts = [];
      if (attachment?.created_at) metaParts.push(formatDate(attachment.created_at));
      if (attachment?.size_bytes !== undefined) metaParts.push(formatBytes(attachment.size_bytes));
      els.filePreviewTitle.textContent = fileName;
      els.filePreviewMeta.textContent = metaParts.join(' · ');
      if (preview.loading) {
        els.filePreviewStatus.textContent = 'ЗАГРУЖАЕМ ИЗОБРАЖЕНИЕ...';
        els.filePreviewStatus.dataset.state = 'loading';
        els.filePreviewImage.hidden = true;
        els.filePreviewImage.removeAttribute('src');
        return;
      }
      if (preview.error) {
        els.filePreviewStatus.textContent = preview.error;
        els.filePreviewStatus.dataset.state = 'error';
        els.filePreviewImage.hidden = true;
        els.filePreviewImage.removeAttribute('src');
        return;
      }
      els.filePreviewStatus.textContent = '';
      els.filePreviewStatus.dataset.state = 'ready';
      if (els.filePreviewImage.getAttribute('src') !== preview.objectUrl) {
        els.filePreviewImage.src = preview.objectUrl;
      }
      els.filePreviewImage.alt = 'Предпросмотр файла ' + fileName;
      els.filePreviewImage.hidden = false;
    }

    function handleFilePreviewKeydown(event) {
      if (event.key !== 'Escape') return;
      const previewOpen = Boolean(state.filePreview?.loading || state.filePreview?.objectUrl || state.filePreview?.error);
      if (!previewOpen) return;
      event.preventDefault();
      clearFilePreview();
    }

    function handleAttachmentThumbnailError(event) {
      const image = event.target;
      if (!(image instanceof HTMLImageElement) || !image.classList.contains('file-row__thumb-image')) return;
      image.hidden = true;
      image.removeAttribute('src');
      image.closest('.file-row__thumb-button')?.classList.add('is-broken');
    }

    async function previewActiveCardAttachment(attachmentId) {
      const attachment = findCardAttachment(state.activeCard, attachmentId);
      if (!state.editingId || !attachment) {
        clearFilePreview();
        setStatus('ФАЙЛ НЕ НАЙДЕН В КАРТОЧКЕ.', true);
        return;
      }
      if (!attachmentExistsOnDisk(attachment)) {
        clearFilePreview();
        setStatus('ФАЙЛ ЕСТЬ В СПИСКЕ, НО ОТСУТСТВУЕТ НА ДИСКЕ СЕРВЕРА.', true);
        return;
      }
      if (!attachmentIsPreviewable(attachment)) {
        setStatus('ЭТО ВЛОЖЕНИЕ НЕЛЬЗЯ ПОКАЗАТЬ В ИНТЕРФЕЙСЕ.', true);
        return;
      }
      if (String(state.filePreview?.attachmentId || '') === String(attachment.id || '') && (state.filePreview.loading || state.filePreview.objectUrl || state.filePreview.error)) {
        clearFilePreview();
        return;
      }
      clearFilePreview({ sync: false });
      const request = {
        attachmentId: String(attachment.id || '').trim(),
        fileName: String(attachment.file_name || '').trim(),
        objectUrl: '',
        loading: true,
        error: '',
      };
      state.filePreview = request;
      const cardId = String(state.editingId);
      const viewer = state.viewerStateGeneration;
      const session = state.operatorSessionToken;
      const editing = state.cardEditingGeneration || 0;
      const isCurrent = () => state.filePreview === request
        && state.viewerStateGeneration === viewer && state.operatorSessionToken === session
        && (state.cardEditingGeneration || 0) === editing && String(state.editingId) === cardId
        && Boolean(findCardAttachment(state.activeCard, attachment.id));
      syncFilePreview(state.activeCard);
      try {
        const { blob } = await fetchAttachmentBlob(withAccessToken(attachmentDownloadPath(state.editingId, attachment.id)), {
          networkErrorMessage: 'НЕ УДАЛОСЬ ЗАГРУЗИТЬ ИЗОБРАЖЕНИЕ. ПРОВЕРЬ СЕТЬ И ДОСТУП К ДОСКЕ.',
        });
        if (!isCurrent()) return;
        const blobMimeType = normalizeAttachmentMimeType(blob.type);
        const attachmentMimeType = normalizeAttachmentMimeType(attachment.mime_type || '');
        if (!blobMimeType.startsWith('image/') && !attachmentMimeType.startsWith('image/')) {
          throw new Error('ФАЙЛ НЕ ЯВЛЯЕТСЯ ИЗОБРАЖЕНИЕМ ДЛЯ ПРОСМОТРА.');
        }
        Object.assign(request, {
          objectUrl: URL.createObjectURL(blob),
          loading: false,
          error: '',
        });
        syncFilePreview(state.activeCard);
      } catch (error) {
        if (!isCurrent()) return;
        revokeFilePreviewObjectUrl();
        Object.assign(request, {
          objectUrl: '',
          loading: false,
          error: String(error?.message || 'НЕ УДАЛОСЬ ЗАГРУЗИТЬ ИЗОБРАЖЕНИЕ.'),
        });
        syncFilePreview(state.activeCard);
        setStatus(state.filePreview.error, true);
      }
    }

    function renderFiles(card) {
      const perfToken = perfStart('renderFiles');
      const attachments = (card?.attachments || []).filter((item) => !item.removed);
      syncFileDropzone(card);
      els.fileDropMeta.textContent = card?.id
        ? (attachments.length
            ? ('ВЛОЖЕНИЙ: ' + attachments.length + '. ПЕРЕТАЩИТЕ, ВСТАВЬТЕ ИЛИ КЛИКНИТЕ ПО ПОЛЮ ДЛЯ ДОБАВЛЕНИЯ.')
            : 'ПОЛЕ ПУСТО. ПЕРЕТАЩИТЕ ФАЙЛ, НАЖМИТЕ CTRL+V ИЛИ ВСТАВЬТЕ ЧЕРЕЗ КОНТЕКСТНОЕ МЕНЮ.')
        : 'СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ, ЗАТЕМ ДОБАВЛЯЙТЕ ВЛОЖЕНИЯ.';
      els.fileList.innerHTML = attachments.length
        ? attachments.map((item) => {
            const downloadUrl = attachmentDownloadPath(card.id, item.id);
            const existsOnDisk = attachmentExistsOnDisk(item);
            const previewOpen = String(state.filePreview?.attachmentId || '') === String(item.id || '') && (state.filePreview.loading || state.filePreview.objectUrl || state.filePreview.error);
            const thumbnailHtml = renderAttachmentThumbnailHtml(item, downloadUrl);
            const previewButtonHtml = attachmentIsPreviewable(item)
              ? '<button class="btn btn--ghost' + (previewOpen ? ' is-active' : '') + '" type="button" data-preview-file="' + escapeHtml(item.id) + '">' + (previewOpen ? 'СКРЫТЬ' : 'ПРОСМОТР') + '</button>'
              : '';
            const downloadButtonHtml = existsOnDisk
              ? '<a class="btn" href="' + downloadUrl + '">СКАЧАТЬ</a>'
              : '<button class="btn btn--ghost" type="button" disabled title="Файл отсутствует на диске сервера">СКАЧАТЬ</button>';
            const missingNoteHtml = existsOnDisk
              ? ''
              : '<div class="file-row__missing-note">Файл отсутствует на диске сервера. Запись сохранена в карточке.</div>';
            return '<div class="file-row' + (previewOpen ? ' is-previewing' : '') + (existsOnDisk ? '' : ' is-missing') + '">' + thumbnailHtml + '<div class="file-row__body"><div class="file-row__title">' + escapeHtml(item.file_name) + '</div><div class="log-row__meta">' + escapeHtml(formatDate(item.created_at)) + ' · ' + escapeHtml(formatBytes(item.size_bytes ?? 0)) + '</div>' + missingNoteHtml + '<div class="file-row__actions">' + previewButtonHtml + downloadButtonHtml + '<button class="btn btn--danger" type="button" data-remove-file="' + escapeHtml(item.id) + '">УДАЛИТЬ</button></div></div></div>';
          }).join('')
        : '<div class="log-row__meta">ФАЙЛОВ НЕТ.</div>';
      syncFilePreview(card);
      if (card?.id) {
        state.cardFilesRenderedFor = String(card.id || '') + '|' + String(card.updated_at || '');
      }
      syncCardFilesMutationState();
      perfEnd(perfToken, { card_id: card?.id || '', attachments: attachments.length });
    }

    function renderCardFilesPlaceholder(card, message) {
      syncFileDropzone(card);
      els.fileDropMeta.textContent = card?.id
        ? 'ФАЙЛЫ КАРТОЧКИ'
        : 'СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ, ЗАТЕМ ДОБАВЛЯЙТЕ ВЛОЖЕНИЯ.';
      els.fileList.innerHTML = '<div class="log-row__meta">' + escapeHtml(message || 'ФАЙЛЫ ЗАГРУЗЯТСЯ ПРИ ОТКРЫТИИ ВКЛАДКИ.') + '</div>';
      syncFilePreview(card);
    }

    function renderActiveCardFiles() {
      const card = state.activeCard;
      if (!card?.id) {
        renderFiles(card);
        return;
      }
      if (!state.activeCardIsFull) {
        renderCardFilesPlaceholder(card, 'ЗАГРУЗКА ФАЙЛОВ...');
        return;
      }
      const attachments = Array.isArray(card.attachments) ? card.attachments : [];
      const attachmentStatusLoaded = attachments.every(
        (item) => item?.removed || typeof item?.exists_on_disk === 'boolean'
      );
      if (!attachmentStatusLoaded) {
        const statusKey = 'status|' + String(card.id || '') + '|' + String(card.updated_at || '');
        if (state.cardFilesRenderedFor === statusKey) return;
        renderCardFilesPlaceholder(card, 'ПРОВЕРЯЮ ДОСТУПНОСТЬ ФАЙЛОВ...');
        state.cardFilesRenderedFor = statusKey;
        void refreshActiveCardFiles().catch((error) => {
          if (state.cardFilesRenderedFor !== statusKey) return;
          state.cardFilesRenderedFor = '';
          renderCardFilesPlaceholder(card, 'НЕ УДАЛОСЬ ПРОВЕРИТЬ ДОСТУПНОСТЬ ФАЙЛОВ.');
          setStatus(error.message, true);
        });
        return;
      }
      const renderKey = String(card.id || '') + '|' + String(card.updated_at || '');
      if (state.cardFilesRenderedFor === renderKey) return;
      renderFiles(card);
    }

    function requireSavedCardForFiles({ syncDropzone = false } = {}) {
      if (state.editingId) return true;
      setStatus('СНАЧАЛА СОХРАНИТЕ КАРТОЧКУ.', true);
      if (syncDropzone) syncFileDropzone(null);
      return false;
    }

    async function cardFilesApi(path, options = {}) {
      if (options.method !== 'POST') return api(path, options);
      const controller = new AbortController();
      const timeoutId = globalThis.setTimeout(() => controller.abort(), 90000);
      try {
        return await api(path, { ...options, signal: controller.signal });
      } finally {
        globalThis.clearTimeout(timeoutId);
      }
    }

    async function refreshActiveCardFiles(context = null) {
      const cardId = String(context?.cardId || state.editingId || '').trim();
      if (!cardId) return null;
      const editingContext = context ? null : captureCardEditingContext();
      const version = state.activeCard?.updated_at;
      const isCurrent = context?.isCurrent || (() => editingContext() && String(state.editingId || '').trim() === cardId);
      const data = await cardFilesApi('/api/get_card?card_id=' + encodeURIComponent(cardId));
      if (!isCurrent() || (!context && state.activeCard?.updated_at !== version)) return null;
      if (!mobileCardHasRequiredFields(data?.card) || data.card.id !== cardId || data.card.attachments.some(a => typeof a.id !== 'string' || !a.id || a.id !== a.id.trim() || typeof a.removed !== 'boolean')) throw new Error('КАРТОЧКА НЕ ПОДТВЕРЖДЕНА.');
      if (context?.filesReadbackMatches && !context.filesReadbackMatches(data.card)) throw new Error('СПИСОК ФАЙЛОВ НЕ ПОДТВЕРЖДЕН.');
      const previous = state.activeCard;
      const readWarnings = Array.from(new Set([...(Array.isArray(previous?.read_warnings) ? previous.read_warnings : []), ...(Array.isArray(data.read_warnings) ? data.read_warnings : [])]));
      if (mobileCardEditableFieldsMatch(previous, data.card)) {
        state.activeCard = { ...data.card, read_warnings: readWarnings };
        cacheFullCard(state.activeCard);
      } else {
        state.activeCard = { ...previous, attachments: data.card.attachments, read_warnings: readWarnings };
        state.fullCardCache.delete(cardId);
      }
      state.activeCardIsFull = true;
      renderFiles(state.activeCard);
      return state.activeCard;
    }

    async function removeActiveCardAttachment(attachmentId) {
      const normalizedAttachmentId = String(attachmentId || '').trim();
      if (!normalizedAttachmentId) return null;
      if (state.cardSaveInFlight) {
        setStatus('ДОЖДИТЕСЬ СОХРАНЕНИЯ КАРТОЧКИ.', true);
        return null;
      }
      const context = beginCardFilesMutation({ attachmentId: normalizedAttachmentId });
      if (!context) return null;
      context.filesReadbackMatches = (card) => attachmentRemovalConfirmed(card, normalizedAttachmentId);
      let writeAccepted = false;
      try {
        await cardFilesApi('/api/remove_card_attachment', {
          method: 'POST',
          body: {
            card_id: context.cardId,
            attachment_id: normalizedAttachmentId,
            actor_name: context.actorName,
            source: 'ui',
          },
        });
        writeAccepted = true;
        if (!context.isCurrent()) return null;
        const card = await refreshActiveCardFiles(context);
        if (!card || !context.isCurrent()) return null;
        state.cardJournalLoadedFor = '';
        setStatus('ФАЙЛ УДАЛЕН.', false);
        await refreshSnapshot(true);
        return card;
      } catch (error) {
        if (!context.ownsRequest()) return null;
        let readback = null;
        try {
          readback = await refreshActiveCardFiles(context);
        } catch (_) {
          readback = null;
        }
        if (!context.isCurrent()) return null;
        if (!writeAccepted && attachmentRemovalRejected(error)) {
          setStatus(String(error?.message || 'НЕ УДАЛОСЬ УДАЛИТЬ ФАЙЛ.'), true);
          return null;
        }
        const confirmed = attachmentRemovalConfirmed(readback, normalizedAttachmentId);
        setStatus(
          confirmed
            ? 'ПРИ ПРОВЕРКЕ ФАЙЛ ОТМЕЧЕН УДАЛЁННЫМ.'
            : 'РЕЗУЛЬТАТ УДАЛЕНИЯ НЕ ОПРЕДЕЛЕН. ОБНОВИТЕ КАРТОЧКУ.',
          !confirmed,
        );
        return confirmed ? readback : null;
      } finally {
        finishCardFilesMutation(context);
      }
    }

    function formatJournalDayLabel(key) {
      // A legacy response may include only the business date without a label.
      if (key === 'unknown') return 'без даты';
      const date = new Date(key + 'T00:00:00Z');
      if (Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== key) return key;
      const weekdays = ['воскресенье', 'понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота'];
      return key.split('-').reverse().join('.') + ', ' + weekdays[date.getUTCDay()];
    }

    function formatJournalTime(value) {
      if (!value) return '—';
      const display = businessDisplayDateTime(value);
      if (!display) return String(value);
      return display.split(' ')[1]?.slice(0, 5) || '—';
    }

    function cardJournalPluralRu(count, one, few, many) {
      const value = Math.abs(finiteNumber(count));
      const lastDigit = value % 10;
      const lastTwo = value % 100;
      if (lastDigit === 1 && lastTwo !== 11) return one;
      if (lastDigit >= 2 && lastDigit <= 4 && (lastTwo < 10 || lastTwo >= 20)) return few;
      return many;
    }

    function cardJournalCountText(count, one, few, many) {
      const value = finiteNumber(count);
      return value + ' ' + cardJournalPluralRu(value, one, few, many);
    }

    function cardJournalEntriesFromPayload(payload) {
      if (Array.isArray(payload?.entries)) return payload.entries;
      if (Array.isArray(payload?.timeline)) return payload.timeline;
      return [];
    }

    function buildCardJournalDays(entries, days) {
      const groups = Array.isArray(days) ? days : [];
      if (groups.some((day) => Array.isArray(day?.entries) && day.entries.length)) return groups;
      const labels = new Map(groups.map((day) => [day?.key, day?.label]));
      const byDay = new Map();
      entries.forEach((entry) => {
        const key = String(entry?.day_key || entry?.date || '').trim() || 'unknown';
        if (!byDay.has(key)) {
          byDay.set(key, { key, label: labels.get(key) || formatJournalDayLabel(key), entries: [] });
        }
        byDay.get(key).entries.push(entry);
      });
      return Array.from(byDay.values()).sort((left, right) => right.key.localeCompare(left.key));
    }

    function cardJournalStripIcon(value) {
      return String(value ?? '').replace(/^[\s\uFE0F\u200D\u2600-\u27BF\uD800-\uDFFF]+/g, '').trim();
    }

    function cardJournalCollapsedText(value) {
      return String(value ?? '')
        .replace(/\r/g, '')
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .join(' · ');
    }

    function cardJournalEnsurePeriod(value) {
      const text = String(value ?? '').trim();
      if (!text) return '';
      return /[.!?…:]$/.test(text) ? text : text + '.';
    }

    function cardJournalLineParts(entry) {
      return String(entry?.display_line || '').split('|').map((item) => item.trim()).filter(Boolean);
    }

    function cardJournalActorName(entry) {
      const lineParts = cardJournalLineParts(entry);
      return cardJournalStripIcon(lineParts[2] || entry?.display_actor_name || entry?.actor_name || 'неизвестно') || 'неизвестно';
    }

    function cardJournalActionLabel(entry) {
      const lineParts = cardJournalLineParts(entry);
      return cardJournalStripIcon(entry?.action_label || entry?.human_message || entry?.message || lineParts[1] || 'Событие') || 'Событие';
    }

    function cardJournalEventSentence(entry) {
      const actor = cardJournalActorName(entry);
      const action = cardJournalEnsurePeriod(cardJournalActionLabel(entry));
      return '<strong>' + escapeHtml(actor) + '</strong> · ' + escapeHtml(action);
    }

    function renderCardJournalBlock(block) {
      const item = block && typeof block === 'object' ? block : {};
      const title = cardJournalStripIcon(item.title || item.label || 'Запись журнала');
      const text = String(item.text ?? '').replace(/\r/g, '').trimEnd();
      const isEmpty = Boolean(item.is_empty) || !text.trim();
      const removed = String(item.change_kind || '').toLowerCase() === 'removed';
      let html = '<div class="card-journal-block' + (isEmpty ? ' card-journal-block--empty' : '') + '">';
      if (title) html += '<div class="card-journal-block__head">' + escapeHtml(title) + '</div>';
      if (!isEmpty) {
        html += '<pre class="card-journal-block__text">' + escapeHtml(text) + '</pre>';
      } else if (removed) {
        html += '<div class="card-journal-block__text">Текущее значение очищено.</div>';
      }
      return html + '</div>';
    }

    function cardJournalBlockParts(block) {
      const item = block && typeof block === 'object' ? block : {};
      const title = cardJournalStripIcon(item.title || item.label || '');
      const rawText = String(item.text ?? '').replace(/\r/g, '').trimEnd();
      const removed = String(item.change_kind || '').toLowerCase() === 'removed';
      const displayText = rawText.trim() ? rawText : (removed ? 'Текущее значение очищено.' : '');
      const summary = cardJournalCollapsedText(displayText);
      if (!title && !summary) return { inlineHtml: '', blockHtml: '' };
      const valueLines = displayText.split('\n').filter((line) => line.trim());
      const isFullValue = Boolean(item.is_full_value);
      const isLong = isFullValue || displayText.length > 140 || valueLines.length > 2;
      if (!isLong) {
        const inlineText = title && summary ? title + ': ' + summary : (title || summary);
        return {
          inlineHtml: inlineText ? ' <span class="card-journal-detail">' + escapeHtml(cardJournalEnsurePeriod(inlineText)) + '</span>' : '',
          blockHtml: '',
        };
      }
      return {
        inlineHtml: '',
        blockHtml: renderCardJournalBlock({
          ...item,
          title,
          text: displayText,
          is_empty: Boolean(item.is_empty) && !summary,
          change_kind: item.change_kind || (removed ? 'removed' : 'changed'),
        }),
      };
    }

    function renderCardJournalDetailLines(detailLines) {
      const lines = Array.isArray(detailLines) ? detailLines : [];
      let inlineHtml = '';
      let blockHtml = '';
      let captureAfter = false;
      let blockLines = [];
      const flushBlock = () => {
        if (!blockLines.length) return;
        blockHtml += renderCardJournalBlock({
          title: 'Опубликованное значение',
          text: blockLines.join('\n'),
        });
        blockLines = [];
      };

      lines.forEach((line) => {
        const raw = String(line ?? '').replace(/\r/g, '').trimEnd();
        const trimmed = raw.trim();
        if (!trimmed) return;
        const lower = trimmed.toLowerCase();
        if (lower === 'до:' || lower === 'до') {
          flushBlock();
          captureAfter = false;
          return;
        }
        if (lower === 'после:' || lower === 'после') {
          flushBlock();
          captureAfter = true;
          return;
        }
        if (captureAfter) {
          blockLines.push(raw.replace(/^\s{2}/, ''));
          return;
        }
        const isSummary = trimmed.startsWith('Что произошло:');
        const text = isSummary ? trimmed.replace(/^Что произошло:\s*/i, '') : trimmed;
        inlineHtml += ' <span class="card-journal-detail">' + escapeHtml(cardJournalEnsurePeriod(text)) + '</span>';
      });
      flushBlock();
      return { inlineHtml, blockHtml };
    }

    function renderCardJournalDetails(entry) {
      const blocks = Array.isArray(entry?.journal_blocks)
        ? entry.journal_blocks
        : (Array.isArray(entry?.published_blocks) ? entry.published_blocks : []);
      if (blocks.length) {
        return blocks.reduce((acc, block) => {
          const parts = cardJournalBlockParts(block);
          acc.inlineHtml += parts.inlineHtml;
          acc.blockHtml += parts.blockHtml;
          return acc;
        }, { inlineHtml: '', blockHtml: '' });
      }
      const detailLines = Array.isArray(entry?.detail_lines)
        ? entry.detail_lines
        : (entry?.details_text ? String(entry.details_text).split('\n') : []);
      return renderCardJournalDetailLines(detailLines);
    }

    function renderCardJournalEntry(entry) {
      const lineParts = cardJournalLineParts(entry);
      const time = escapeHtml(entry?.time_short || formatJournalTime(entry?.business_timestamp || entry?.timestamp) || lineParts[0] || '—');
      const deletionClass = entry?.has_deletion ? ' card-journal-entry--deletion' : '';
      const blockParts = renderCardJournalDetails(entry);
      return '<article class="card-journal-entry' + deletionClass + '"><div class="card-journal-entry__time">' + time + '</div><div class="card-journal-entry__content"><div class="card-journal-entry__sentence">' + cardJournalEventSentence(entry) + blockParts.inlineHtml + '</div>' + blockParts.blockHtml + '</div></article>';
    }

    function buildCardJournalHtml(payload) {
      const data = payload || {};
      const meta = data.meta || {};
      const totals = data.totals || {};
      const entries = cardJournalEntriesFromPayload(data);
      const days = buildCardJournalDays(entries, data.days);
      const returned = finiteNonNegativeNumber(totals.count ?? meta.events_returned, entries.length);
      const total = finiteNonNegativeNumber(meta.events_total, returned);
      const currentLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(0, finiteNumber(meta.limit ?? state.cardJournalLimit ?? returned, CARD_JOURNAL_INITIAL_LIMIT)));
      const nextLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, total || CARD_JOURNAL_MAX_LIMIT, currentLimit + CARD_JOURNAL_LIMIT_STEP);
      const totalLabel = cardJournalCountText(total, 'событие', 'события', 'событий');
      const returnedLabel = returned === total ? totalLabel : 'показано ' + returned + ' из ' + totalLabel;
      let html = '<div class="card-journal-header"><div><div class="card-journal-header__title">Журнал карточки</div><div class="card-journal-header__subtitle">' + escapeHtml(meta.card_heading || 'Карточка') + '</div></div><div class="card-journal-header__meta">' + escapeHtml(returnedLabel + ' · новые сверху') + '</div></div>';
      if (meta.has_more) {
        html += '<div class="card-journal-note">Показаны последние события. Остальная история загрузится по запросу.</div>';
      }
      if (!entries.length && !days.length) {
        return html + '<div class="card-journal-empty">Журнал пуст.</div>';
      }
      days.forEach((day) => {
        const dayEntries = Array.isArray(day?.entries) ? day.entries : [];
        html += '<section class="card-journal-day"><div class="card-journal-day__label">' + escapeHtml(day?.label || day?.key || 'без даты') + '</div><div class="card-journal-events">';
        html += dayEntries.map(renderCardJournalEntry).join('');
        html += '</div></section>';
      });
      if (meta.has_more && nextLimit > currentLimit) {
        html += '<div class="card-journal-more"><button class="btn btn--ghost" type="button" data-card-journal-load-more="' + nextLimit + '">ПОКАЗАТЬ ЕЩЁ</button></div>';
      }
      return html;
    }

    function renderLogs(payload) {
      const data = Array.isArray(payload) ? { events: payload } : (payload || {});
      const text = String(data?.markdown || data?.text || buildCardJournalFallbackText(data?.events || data?.entries || []));
      if (data?.meta?.schema_version === 'card_journal.v2' || Array.isArray(data?.entries) || Array.isArray(data?.days)) {
        els.logList.className = 'card-journal-view';
        els.logList.innerHTML = buildCardJournalHtml(data);
        return;
      }
      els.logList.className = 'card-journal-text';
      els.logList.textContent = text;
    }

    function archiveCardSearchText(card) {
      return normalizeClientSearchText([
        cardHeading(card),
        card?.title,
        card?.vehicle,
        card?.client,
        card?.customer,
        card?.license_plate,
        card?.column,
        formatDate(card?.updated_at),
        stripDescriptionFormatting(card?.description || ''),
      ].filter(Boolean).join(' '));
    }

    function filteredArchiveCards() {
      const cards = Array.isArray(state.archiveCards) ? state.archiveCards : [];
      const query = normalizeClientSearchText(state.archiveQuery || '');
      if (!query) return cards;
      return cards.filter((card) => archiveCardSearchText(card).includes(query));
    }

    function renderArchiveSearchMeta(total, visible) {
      if (!els.archiveSearchMeta) return;
      const query = String(state.archiveQuery || '').trim();
      els.archiveSearchMeta.textContent = query
        ? ('НАЙДЕНО: ' + visible + ' ИЗ ' + total + ' ПО ПОКАЗАННЫМ ' + ARCHIVE_PREVIEW_LIMIT)
        : ('ПОКАЗАНО: ' + visible + ' ИЗ ' + total + ' ПОСЛЕДНИХ АРХИВНЫХ КАРТОЧЕК');
    }

    function renderCompactArchiveRows(cards) {
      return cards.map((card) => {
        const heading = cardHeading(card);
        const compactDescription = stripDescriptionFormatting(card.description || 'Описание не указано').replace(/\s+/g, ' ').trim();
        const summary = compactDescription.length > 180 ? compactDescription.slice(0, 177) + '...' : compactDescription;
        const restoreLabel = 'Вернуть карточку ' + heading;
        return '<div class="archive-row archive-row--compact"><div class="archive-row__main"><div class="archive-row__title" title="' + escapeHtml(heading) + '">' + escapeHtml(heading) + '</div><div class="archive-row__summary" title="' + escapeHtml(compactDescription || 'Описание не указано') + '">' + escapeHtml(summary || 'Описание не указано') + '</div></div><div class="archive-row__side"><div class="archive-row__meta">АРХИВ: ' + escapeHtml(formatDate(card.updated_at)) + '</div><button class="btn" data-restore-card="' + escapeHtml(card.id) + '" aria-label="Вернуть карточку ' + escapeHtml(heading) + '" title="' + escapeHtml(restoreLabel) + '">ВЕРНУТЬ</button></div></div>';
      }).join('');
    }

    function gptWallMetaText(meta) {
      return 'СОБРАНО: ' + formatDate(meta.generated_at) +
        ' | СТОЛБЦОВ: ' + (meta.columns ?? 0) +
        ' | АКТИВНЫХ: ' + (meta.active_cards ?? 0) +
        ' | АРХИВ: ' + (meta.archived_cards ?? 0) +
        ' | СТИКЕРОВ: ' + (meta.stickies ?? 0) +
        ' | СОБЫТИЙ: ' + (meta.events_total ?? 0);
    }

    function normalizeGptWallView(value) {
      return value === 'event_log' ? 'event_log' : 'board_content';
    }

    function buildReadableGptWallEvents(data) {
      const events = Array.isArray(data?.events) ? data.events : [];
      if (!events.length) return 'СОБЫТИЙ НЕТ.';
      return events.map((event, index) => {
        const lines = [
          '[event ' + (index + 1) + ']',
          'time: ' + (event?.timestamp || 'вЂ”'),
          'actor: ' + (event?.actor_name || 'вЂ”'),
          'source: ' + (event?.source || 'вЂ”'),
          'action: ' + (event?.action || 'вЂ”'),
          'message: ' + (event?.message || 'вЂ”'),
        ];
        const cardRef = event?.card_short_id || event?.card_id || '';
        if (cardRef) lines.push('card: ' + cardRef);
        if (event?.card_heading) lines.push('heading: ' + event.card_heading);
        if (event?.details_text) lines.push('details: ' + String(event.details_text).replace(/\r?\n/g, ' / '));
        return lines.join('\n');
      }).join('\n\n');
    }

    function gptWallSectionMetaText(view, data) {
      const meta = data?.meta || {};
      const sections = data?.sections || {};
      const section = sections?.[view] || {};
      if (view === 'event_log') {
        const sectionMeta = section?.meta || {};
        return 'ЖУРНАЛ СОБЫТИЙ | СОБРАНО: ' + formatDate(sectionMeta.generated_at || meta.generated_at) +
          ' | ПОКАЗАНО: ' + (sectionMeta.events_returned ?? meta.events_returned ?? 0) +
          ' | ВСЕГО: ' + (sectionMeta.events_total ?? meta.events_total ?? 0);
      }
      return 'СОДЕРЖАНИЕ ДОСКИ | ' + gptWallMetaText(section?.meta || meta);
    }

    function gptWallSectionText(view, data) {
      const sections = data?.sections || {};
      const section = sections?.[view] || {};
      if (view === 'event_log') {
        return section?.text || buildReadableGptWallEvents(data);
      }
      return section?.text || data?.text || 'ДАННЫХ НЕТ.';
    }

    function renderGptWallView() {
      const view = normalizeGptWallView(state.gptWallView);
      if (els.gptWallBoardTab) els.gptWallBoardTab.classList.toggle('is-active', view === 'board_content');
      if (els.gptWallEventsTab) els.gptWallEventsTab.classList.toggle('is-active', view === 'event_log');
      els.gptWallMeta.textContent = gptWallSectionMetaText(view, state.gptWall);
      els.gptWallText.dataset.wallView = view;
      els.gptWallText.textContent = gptWallSectionText(view, state.gptWall);
    }

    function setGptWallView(view) {
      state.gptWallView = normalizeGptWallView(view);
      renderGptWallView();
    }

    function setModalListError(metaEl, listEl, metaText, bodyText) {
      metaEl.textContent = metaText;
      listEl.innerHTML = '<div class="log-row__meta">' + escapeHtml(bodyText) + '</div>';
    }

    function setModalTextError(metaEl, textEl, metaText, bodyText) {
      metaEl.textContent = metaText;
      textEl.textContent = bodyText;
    }

    function renderArchive() {
      const totalCards = Array.isArray(state.archiveCards) ? state.archiveCards : [];
      const cards = filteredArchiveCards();
      renderArchiveSearchMeta(totalCards.length, cards.length);
      els.archiveList.innerHTML = cards.length
        ? renderCompactArchiveRows(cards)
        : state.archiveLoading
          ? '<div class="log-row__meta">ЗАГРУЗКА АРХИВА...</div>'
        : String(state.archiveQuery || '').trim()
          ? '<div class="log-row__meta">ПО ПОКАЗАННЫМ АРХИВНЫМ КАРТОЧКАМ НИЧЕГО НЕ НАЙДЕНО.</div>'
        : '<div class="log-row__meta">АРХИВ ПУСТ.</div>';
    }

    function clearCardOpenSideEffectTimer() {
      if (state.cardOpenSideEffectTimer) {
        window.clearTimeout(state.cardOpenSideEffectTimer);
        state.cardOpenSideEffectTimer = null;
      }
      state.cardOpenSideEffectCardId = '';
    }

    function recordCardOpenSideEffects(cardId, fromBoard = false) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      const viewerStateGeneration = state.viewerStateGeneration;
      clearCardOpenSideEffectTimer();
      const currentCard = (state.activeCard?.id === normalizedCardId ? state.activeCard : null) || snapshotCardById(normalizedCardId);
      const suppression = state.cardSeenSuppressions.get(normalizedCardId);
      const shouldMarkSeen = Boolean(currentCard?.is_unread || currentCard?.has_unseen_update || suppression?.pending
        || (fromBoard && !hasConfirmedCardSeenReceipt(normalizedCardId)));
      if (shouldMarkSeen) {
        markCardSeenOptimistically(normalizedCardId);
        deferCardSeen(normalizedCardId, {
          force: true,
          delayMs: CARD_OPEN_SIDE_EFFECT_DELAY_MS,
          expectedUpdatedAt: currentCard?.updated_at || '',
        });
      }
      state.cardOpenSideEffectCardId = normalizedCardId;
      state.cardOpenSideEffectTimer = window.setTimeout(() => {
        state.cardOpenSideEffectTimer = null;
        if (viewerStateGeneration !== state.viewerStateGeneration) return;
        if (state.cardOpenSideEffectCardId !== normalizedCardId) return;
        api('/api/open_card', {
          method: 'POST',
          body: {
            card_id: normalizedCardId,
            return_card: false,
            mark_seen: false,
          },
        }).catch(() => {});
      }, CARD_OPEN_SIDE_EFFECT_DELAY_MS);
    }

    async function openCardWorkspace(cardId, { closeModalEl = null, openCardModalEl = true, openRepairOrder = false, repairOrderParentLayer = '', fromBoard = false } = {}) {
      return perfMeasureAsync('openCardWorkspace', async () => {
        const normalizedCardId = String(cardId || '').trim();
        if (!normalizedCardId) return null;
        if (!prepareDesktopCardWorkspace()) return null;
        const openingShell = openCardModalEl && !closeModalEl && !openRepairOrder ? beginCardOpeningShell(normalizedCardId) : null;
        if (state.cardOpeningShell && state.cardOpeningShell !== openingShell) closeCardModal();
        const viewerStateGeneration = state.viewerStateGeneration;
        const operatorSessionToken = state.operatorSessionToken;
        const hydrationSeq = state.cardHydrationSeq + 1;
        state.cardHydrationSeq = hydrationSeq;
        const editingGeneration = state.cardEditingGeneration;
        const isCurrent = () => state.viewerStateGeneration === viewerStateGeneration
          && state.operatorSessionToken === operatorSessionToken
          && state.cardHydrationSeq === hydrationSeq && state.cardEditingGeneration === editingGeneration
          && !state.mobileCardId && !state.mobileCardCreating && !state.mobileCardSaving && !state.mobileCardFilesBusy
          && !state.mobileRepairOrderCardId && !state.mobileRepairOrderLoading && !state.mobileRepairOrderSaving
          && (!openingShell || (state.cardOpeningShell === openingShell && els.cardModal?.classList.contains('is-open')));
        // Vehicle links can change without a card revision.
        try {
          const request = fetchFullCard(normalizedCardId);
          if (openingShell) openingShell.request = state.cardFetchInFlight.get(normalizedCardId);
          const fullCard = await request.catch((error) => {
            if (isCurrent()) throw error;
            return null;
          });
          if (!isCurrent()) return null;
          if (!fullCard) {
            setStatus('НЕ УДАЛОСЬ ЗАГРУЗИТЬ КАРТОЧКУ.', true);
            return null;
          }
          if (openCardModalEl) {
            if (closeModalEl) popModal(modalKeyForElement(closeModalEl));
            openCardModal(fullCard, { cardIsFull: true });
          } else {
            applyCardModalState(fullCard, { cardIsFull: true });
          }
          recordCardOpenSideEffects(normalizedCardId, fromBoard);
          if (openRepairOrder) {
            state.repairOrderParentLayer = String(repairOrderParentLayer || (openCardModalEl ? 'card' : '')).trim();
            await openRepairOrderModal();
          }
          return fullCard;
        } finally {
          if (openingShell && state.cardOpeningShell === openingShell) closeCardModal();
        }
      });
    }

    function beginCardOpeningShell(cardId) {
      const modal = els.cardModal;
      if (!modal?.dataset || (modal.classList.contains('is-open') && !state.cardOpeningShell)) return null;
      const alreadyOpen = state.cardOpeningShell;
      const opening = state.cardOpeningShell = { cardId };
      modal.dataset.cardLoading = 'true';
      if (!alreadyOpen) pushModal('card', modal);
      els.cardModalCloseButtonTop?.focus({ preventScroll: true });
      return opening;
    }

    async function openRepairOrderCard(cardId, { parentLayer = 'repair-orders', isOwner } = {}) {
      if (!prepareDesktopCardWorkspace()) return;
      if (state.cardOpeningShell) closeCardModal();
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      if (els.repairOrderModal?.classList.contains('is-open') && !closeRepairOrderModal()) return;
      state.cardHydrationSeq += 1;
      let editingContext = captureCardEditingContext();
      const parentEntry = (state.modalStack || []).find((entry) => entry?.key === String(parentLayer || 'repair-orders').trim());
      const isCurrent = () => editingContext() && !state.mobileCardId && !state.mobileCardCreating
        && !state.mobileCardSaving && !state.mobileCardFilesBusy
        && !state.mobileRepairOrderCardId && !state.mobileRepairOrderLoading && !state.mobileRepairOrderSaving
        && (!parentEntry || (state.modalStack || []).includes(parentEntry)) && (!isOwner || isOwner());
      try {
        const data = await api('/api/get_repair_order', {
          method: 'POST',
          body: {
            card_id: normalizedCardId,
            actor_name: state.actor,
            source: 'ui',
            create_if_missing: true,
          },
        });
        if (!isCurrent()) return;
        if (!repairOrderOpenResponseValid(data, normalizedCardId)) {
          throw new Error('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ ЗАКАЗ-НАРЯД И КАРТОЧКУ.');
        }
        isOwner = null;
        const updatedCard = repairOrderResponseCard(data, data?.repair_order || {});
        state.activeCard = updatedCard;
        state.editingId = updatedCard?.id || normalizedCardId;
        state.pendingCardClientId = updatedCard?.client_id || '';
        state.repairOrderParentLayer = String(parentLayer || 'repair-orders').trim();
        const opening = openRepairOrderModal({ preloadedRepairOrderData: data });
        // Opening synchronously advances its own repair-order context before awaiting.
        editingContext = captureCardEditingContext();
        await opening;
      } catch (error) {
        if (isCurrent()) setStatus(error.message, true);
      }
    }

    function updateRepairOrdersTabs() {
      const normalizedFilter = normalizeRepairOrderStatus(state.repairOrdersFilter);
      const isClosed = normalizedFilter === 'closed';
      const isReady = normalizedFilter === 'ready';
      const repairOrdersDialog = els.repairOrdersModal ? els.repairOrdersModal.querySelector('.dialog--repair-orders') : null;
      if (els.repairOrdersOpenTab) els.repairOrdersOpenTab.classList.toggle('is-active', normalizedFilter === 'open');
      if (els.repairOrdersReadyTab) els.repairOrdersReadyTab.classList.toggle('is-active', isReady);
      if (els.repairOrdersClosedTab) els.repairOrdersClosedTab.classList.toggle('is-active', isClosed);
      if (els.repairOrdersModal) els.repairOrdersModal.dataset.repairOrdersFilter = normalizedFilter;
      if (repairOrdersDialog) repairOrdersDialog.dataset.repairOrdersFilter = normalizedFilter;
      syncRepairOrdersLayout();
    }

    function repairOrdersIsClosedView(status = state.repairOrdersFilter) {
      return normalizeRepairOrderStatus(status) === 'closed';
    }

    function normalizeRepairOrdersSearchField(value) {
      const normalized = String(value || '').trim().toLowerCase();
      return REPAIR_ORDER_SEARCH_FIELDS.includes(normalized) ? normalized : 'summary';
    }

    function repairOrdersSearchPlaceholder(field = state.repairOrdersSearchField) {
      const normalized = normalizeRepairOrdersSearchField(field);
      if (normalized === 'number') return 'поиск по номеру заказ-наряда';
      if (normalized === 'date') return 'поиск по дате';
      if (normalized === 'client') return 'поиск по клиенту';
      if (normalized === 'phone') return 'поиск по телефону';
      if (normalized === 'vehicle') return 'поиск по автомобилю';
      if (normalized === 'license_plate') return 'поиск по госномеру';
      return 'поиск по сути карточки';
    }

    function repairOrdersTableHeadSearchableHtml(label, field) {
      const normalizedField = normalizeRepairOrdersSearchField(field);
      const activeClass = state.repairOrdersSearchField === normalizedField ? ' is-active' : '';
      const labelText = String(label || '').trim();
      const titleText = 'Искать по графе ' + labelText.toLowerCase();
      return '<div class="repair-orders-table-head__searchable"><span>' + escapeHtml(labelText) + '</span><button class="repair-orders-search-scope' + activeClass + '" type="button" data-repair-orders-search-field="' + escapeHtml(normalizedField) + '" aria-label="' + escapeHtml(titleText) + '" title="' + escapeHtml(titleText) + '"></button></div>';
    }

    function repairOrdersTableHeadSummaryCellHtml() {
      return '<div class="repair-orders-table-head__searchable-group">'
        + repairOrdersTableHeadSearchableHtml('Смысл карточки', 'summary')
        + repairOrdersTableHeadSearchableHtml('Госномер', 'license_plate')
        + '</div>';
    }

    function repairOrdersColumnsValue() {
      return 'minmax(35px, 46px) minmax(67px, 79px) minmax(100px, 116px) minmax(136px, 168px) minmax(147px, 179px) minmax(138px, 168px) minmax(501px, 4.666fr) minmax(82px, 96px) minmax(82px, 96px)';
    }

    function repairOrdersTableHeadHtml() {
      return repairOrdersTableHeadSearchableHtml('№', 'number')
        + repairOrdersTableHeadSearchableHtml('Даты', 'date')
        + '<div>Оплата</div>'
        + repairOrdersTableHeadSearchableHtml('Клиент', 'client')
        + repairOrdersTableHeadSearchableHtml('Телефон', 'phone')
        + repairOrdersTableHeadSearchableHtml('Автомобиль', 'vehicle')
        + repairOrdersTableHeadSummaryCellHtml()
        + '<div class="repair-orders-table-head__sum">Внесено</div>'
        + '<div class="repair-orders-table-head__sum">Сумма</div>';
    }
    function syncRepairOrdersLayout() {
      if (els.repairOrdersModal) {
        els.repairOrdersModal.style.setProperty('--repair-orders-columns', repairOrdersColumnsValue());
      }
      if (els.repairOrdersTableHead) {
        els.repairOrdersTableHead.innerHTML = repairOrdersTableHeadHtml();
      }
    }

    function setRepairOrdersSearchLoading(isLoading) {
      state.repairOrdersSearchLoading = Boolean(isLoading);
      if (els.repairOrdersSearchSpinner) {
        els.repairOrdersSearchSpinner.classList.toggle('is-active', state.repairOrdersSearchLoading);
      }
    }

    function normalizeRepairOrdersSortBy(value) {
      const normalized = String(value || '').trim().toLowerCase();
      return REPAIR_ORDER_SORT_FIELDS.includes(normalized) ? normalized : 'number';
    }

    function normalizeRepairOrdersSortDir(value) {
      const normalized = String(value || '').trim().toLowerCase();
      return REPAIR_ORDER_SORT_DIRECTIONS.includes(normalized) ? normalized : 'desc';
    }

    function syncRepairOrdersControls() {
      if (els.repairOrdersSearchInput) {
        const query = String(state.repairOrdersQuery || '');
        if (els.repairOrdersSearchInput.value !== query) els.repairOrdersSearchInput.value = query;
        els.repairOrdersSearchInput.placeholder = repairOrdersSearchPlaceholder(state.repairOrdersSearchField);
      }
      setRepairOrdersSearchLoading(state.repairOrdersSearchLoading);
      if (els.repairOrdersSortBy) els.repairOrdersSortBy.value = normalizeRepairOrdersSortBy(state.repairOrdersSortBy);
      if (els.repairOrdersSortDir) els.repairOrdersSortDir.value = normalizeRepairOrdersSortDir(state.repairOrdersSortDir);
    }

    function repairOrdersRequestPath() {
      const params = new URLSearchParams();
      params.set('limit', String(REPAIR_ORDERS_LIST_LIMIT));
      params.set('status', normalizeRepairOrderStatus(state.repairOrdersFilter));
      params.set('sort_by', normalizeRepairOrdersSortBy(state.repairOrdersSortBy));
      params.set('sort_dir', normalizeRepairOrdersSortDir(state.repairOrdersSortDir));
      if (state.repairOrdersRemoteQuery) {
        params.set('query', state.repairOrdersRemoteQuery);
        params.set('search_field', normalizeRepairOrdersSearchField(state.repairOrdersSearchField));
      }
      return '/api/list_repair_orders?' + params.toString();
    }

    function invalidateRepairOrdersRequests() {
      state.repairOrdersRequestSeq = (state.repairOrdersRequestSeq || 0) + 1;
    }

    async function setRepairOrdersFilter(status, { openModal = false } = {}) {
      state.repairOrdersFilter = normalizeRepairOrderStatus(status);
      if (state.repairOrdersLoadTimer) {
        window.clearTimeout(state.repairOrdersLoadTimer);
        state.repairOrdersLoadTimer = null;
      }
      setRepairOrdersSearchLoading(Boolean(String(state.repairOrdersQuery || '').trim()));
      updateRepairOrdersTabs();
      await loadRepairOrders(openModal);
    }

    function renderRepairOrderRows(section, rows, { syncTotals = true } = {}) {
      const body = repairOrderRowsBody(section);
      closeRepairOrderWorkSalaryPopover();
      body.innerHTML = ensureRepairOrderRows(rows).map((row, index) => repairOrderRowHtml(section, row, index)).join('');
      if (syncTotals) syncRepairOrderTotals();
    }

    function repairOrderParentLayerFromTrigger(trigger) {
      if (!(trigger instanceof Element)) return 'repair-orders';
      if (trigger.closest('#employeesModal')) return 'employees';
      if (trigger.closest('#clientsModal')) return 'clients';
      if (trigger.closest('#cardModal')) return 'card';
      if (trigger.closest('#repairOrdersModal')) return 'repair-orders';
      return 'repair-orders';
    }

    async function handleRepairOrdersListKeydown(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-open-repair-order-card]');
      if (!row) return;
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      await openRepairOrderCard(row.dataset.openRepairOrderCard, { parentLayer: 'repair-orders' });
    }

    async function handleRepairOrdersListClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-open-repair-order-card]');
      if (!(row instanceof HTMLElement)) return;
      event.preventDefault();
      event.stopPropagation();
      await openRepairOrderCard(row.dataset.openRepairOrderCard, { parentLayer: 'repair-orders' });
    }

    function renderGptWall(data) {
      state.gptWall = data;
      renderGptWallView();
    }

    async function loadGptWall(openModal = false) {
      const requestSeq = (state.gptWallRequestSeq || 0) + 1;
      state.gptWallRequestSeq = requestSeq;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const isCurrent = () => state.gptWallRequestSeq === requestSeq
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken;
      return loadModalData('/api/get_gpt_wall', {
        method: 'POST',
        body: { include_archived: true, event_limit: 100 },
        openModal,
        modalEl: els.gptWallModal,
        isCurrent,
        onSuccess: renderGptWall,
        onError: (error) => {
          setModalTextError(els.gptWallMeta, els.gptWallText, 'ОШИБКА ЗАГРУЗКИ СЛОЯ GPT.', error.message);
        },
      });
    }

    repairOrderListTotalText = function(value, fallbackValue = '') {
      return String(value ?? '').trim() || String(fallbackValue ?? '').trim() || '0';
    };

    function filterRepairOrdersItems(items = state.repairOrdersItems) {
      return Array.isArray(items) ? items : [];
    }

    function repairOrdersHiddenWarning() {
      const count = state.repairOrdersMetaState?.inconsistent_total;
      return Number.isSafeInteger(count) && count > 0
        ? 'ЕСТЬ СКРЫТЫЕ ЗАКАЗ-НАРЯДЫ В АРХИВНЫХ КАРТОЧКАХ. ПРОВЕРЬТЕ АРХИВ.' : '';
    }

    function repairOrdersEmptyStateText() {
      const scope = !state.repairOrdersSearchLoading && repairOrdersHiddenWarning() ? 'В СПИСКЕ: ' : '';
      if (String(state.repairOrdersQuery || '').trim()) {
        if (state.repairOrdersSearchLoading) return 'ПОИСК ЗАКАЗ-НАРЯДОВ…';
        return scope + 'ПО ПОИСКУ НИЧЕГО НЕ НАЙДЕНО.';
      }
      if (state.repairOrdersSearchLoading) return 'ЗАГРУЗКА ЗАКАЗ-НАРЯДОВ…';
      const status = normalizeRepairOrderStatus(state.repairOrdersFilter);
      if (status === 'closed') return scope + 'АРХИВ ЗАКАЗ-НАРЯДОВ ПУСТ.';
      if (status === 'ready') return scope + 'ГОТОВЫХ ЗАКАЗ-НАРЯДОВ ПОКА НЕТ.';
      return scope + 'ОТКРЫТЫХ ЗАКАЗ-НАРЯДОВ ПОКА НЕТ.';
    }

    function renderRepairOrdersView(forceDesktop = false) {
      const items = filterRepairOrdersItems(state.repairOrdersItems);
      syncRepairOrdersControls();
      if (state.repairOrdersLoadError && !state.repairOrdersSearchLoading) return;
      const meta = state.repairOrdersMetaState;
      const warning = state.repairOrdersSearchLoading ? '' : [repairOrdersHiddenWarning(), meta?.has_more ? `ПО ФИЛЬТРУ И ПОИСКУ: ПОКАЗАНО ${meta.returned} ИЗ ${meta.total} ЗАКАЗ-НАРЯДОВ.` : ''].filter(Boolean).join(' ');
      els.repairOrdersMeta.textContent = warning;
      els.repairOrdersMeta.hidden = !warning;
      els.repairOrdersMeta.setAttribute('aria-hidden', String(!warning));
      els.repairOrdersList.innerHTML = state.repairOrdersSearchLoading
        ? '<div class="log-row__meta">' + repairOrdersEmptyStateText() + '</div>'
        : items.length
        ? (state.mobileLite && !repairOrdersModalIsOpen() && !forceDesktop ? '' : renderRepairOrderListRows(items))
        : '<div class="log-row__meta">' + repairOrdersEmptyStateText() + '</div>';
      if (state.mobileView === 'repair-orders' && !state.mobileRepairOrderCardId) renderMobileShell();
    }

    renderRepairOrderListRows = function(items) {
      const isClosedView = repairOrdersIsClosedView();
      return items.map((item) => {
        const number = String(item.number || '').trim() || '-';
        const openedAt = repairOrderListDateDisplayValue(item.opened_at || item.created_at || item.date || item.updated_at);
        const closedAt = repairOrderListDateDisplayValue(item.closed_at);
        const displayedDate = isClosedView ? (closedAt || openedAt || '-') : (openedAt || closedAt || '-');
        const vehicle = String(item.vehicle || '').trim() || '-';
        const client = String(item.client || '').trim();
        const phone = String(item.phone || '').trim();
        const clientText = client || '-';
        const phoneText = phone || '-';
        const heading = item.summary || item.reason || item.heading || '-';
        const total = repairOrderListTotalText(item.grand_total, item.works_total);
        const paidTotal = repairOrderListTotalText(item.paid_total_display, item.paid_total);
        const paymentStatus = String(item.payment_status || '').trim().toLowerCase() === 'paid' ? 'paid' : 'unpaid';
        const paymentStatusLabel = String(item.payment_status_label || '').trim() || (paymentStatus === 'paid' ? 'Оплачен' : 'Не оплачен');
      const status = item.status_label || repairOrderStatusLabel(item.status);
      const rawStatus = normalizeRepairOrderStatus(item.status);
      const allTags = normalizeRepairOrderTags(item.tags || []);
      const previewTags = allTags.slice(0, 3);
      const extraTags = allTags.length - previewTags.length;
        const rowLabel = [
          'Заказ-наряд № ' + number, 'Дата: ' + displayedDate, 'Оплата: ' + paymentStatusLabel,
          'Клиент: ' + clientText, 'Телефон: ' + phoneText, 'Автомобиль: ' + vehicle,
          'Описание: ' + heading,
          ...(previewTags.length ? ['Метки: ' + previewTags.map((tag) => tag.label).join(', ') + (extraTags ? ', ещё ' + extraTags : '')] : []),
          'Внесено: ' + paidTotal, 'Сумма: ' + total,
        ].join('. ');
        const tagsHtml = previewTags.length
          ? '<div class="repair-orders-row__tags">' + previewTags.map((tag) => '<span class="tag" data-tag-color="' + escapeHtml(tag.color) + '"><span class="tag__dot"></span>' + escapeHtml(tag.label) + '</span>').join('') + (extraTags > 0 ? '<span class="tag">+' + extraTags + '</span>' : '') + '</div>'
          : '';
          return '<div class="archive-row repair-orders-row' + (/^\d{1,4}$/.test(number) ? '' : ' repair-orders-row--full-number') + '" role="button" tabindex="0" data-open-repair-order-card="' + escapeHtml(item.card_id) + '" aria-label="' + escapeHtml(rowLabel) + '" title="Open repair order">'
            + '<div class="repair-orders-row__cell"><div class="repair-orders-row__number">' + escapeHtml(number) + '</div></div>'
            + '<div class="repair-orders-row__cell"><div class="repair-orders-row__dates"><div class="repair-orders-row__opened">' + escapeHtml(displayedDate) + '</div></div></div>'
            + '<div class="repair-orders-row__cell repair-orders-row__payment-cell"><div class="repair-orders-row__payment-status" data-payment-status="' + escapeHtml(paymentStatus) + '">' + escapeHtml(paymentStatusLabel) + '</div></div>'
            + '<div class="repair-orders-row__cell"><div class="repair-orders-row__client" title="' + escapeHtml(clientText) + '">' + escapeHtml(clientText) + '</div></div>'
            + '<div class="repair-orders-row__cell"><div class="repair-orders-row__phone" title="' + escapeHtml(phoneText) + '">' + escapeHtml(phoneText) + '</div></div>'
          + '<div class="repair-orders-row__cell"><div class="repair-orders-row__vehicle" title="' + escapeHtml(vehicle) + '">' + escapeHtml(vehicle) + '</div></div>'
          + '<div class="repair-orders-row__cell repair-orders-row__title-cell"><div class="repair-orders-row__title" title="' + escapeHtml(heading) + '">' + escapeHtml(heading) + '</div>' + tagsHtml + '</div>'
          + '<div class="repair-orders-row__cell repair-orders-row__paid-cell"><div class="repair-orders-row__paid" data-empty="' + String(paidTotal === '0') + '">' + escapeHtml(paidTotal) + '</div></div>'
          + '<div class="repair-orders-row__cell repair-orders-row__total-cell"><div class="repair-orders-row__total" data-empty="' + String(total === '0') + '">' + escapeHtml(total) + '</div></div>'
          + '</div>';
      }).join('');
    };
    function renderRepairOrders(data, forceDesktop = false) {
      const items = data?.repair_orders || [];
      const meta = data?.meta || {};
      state.repairOrdersLoadError = false;
      if (meta.status === 'open' || meta.status === 'ready' || meta.status === 'closed') state.repairOrdersFilter = meta.status;
      state.repairOrdersSortBy = normalizeRepairOrdersSortBy(meta.sort_by || state.repairOrdersSortBy);
      state.repairOrdersSortDir = normalizeRepairOrdersSortDir(meta.sort_dir || state.repairOrdersSortDir);
      state.repairOrdersRemoteQuery = String(meta.query || '').trim();
      state.repairOrdersItems = Array.isArray(items) ? items : [];
      state.repairOrdersMetaState = meta;
      updateRepairOrdersTabs();
      setRepairOrdersSearchLoading(false);
      renderRepairOrdersView(forceDesktop);
    }

    loadRepairOrders = async function(openModal = false, { silentError = false } = {}) {
      state.repairOrdersRemoteQuery = String(state.repairOrdersQuery || '').trim();
      const requestSeq = (state.repairOrdersRequestSeq || 0) + 1;
      state.repairOrdersRequestSeq = requestSeq;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const requestedStatus = normalizeRepairOrderStatus(state.repairOrdersFilter);
      const isCurrent = () => state.repairOrdersRequestSeq === requestSeq
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken;
      state.repairOrdersLoadError = false;
      setRepairOrdersSearchLoading(true);
      renderRepairOrdersView();
      return loadModalData(repairOrdersRequestPath(), {
        openModal,
        modalEl: els.repairOrdersModal,
        isCurrent,
        reportError: !silentError,
        onSuccess: (data) => {
          const items = data?.repair_orders, meta = data?.meta;
          if (!Array.isArray(items) || !meta || typeof meta !== 'object' || Array.isArray(meta)
              || !items.every((item) => item && typeof item === 'object' && !Array.isArray(item)
                && typeof item.card_id === 'string' && item.card_id && item.card_id === item.card_id.trim()
                && item.status === requestedStatus && ['paid', 'unpaid'].includes(item.payment_status)
                && typeof item.is_paid === 'boolean' && item.is_paid === (item.payment_status === 'paid')
                && ['status_label', 'payment_status_label', 'paid_total', 'paid_total_display', 'works_total', 'grand_total']
                  .every((key) => typeof item[key] === 'string' && item[key].trim()))
              || ![meta.limit, meta.total, meta.returned, meta.inconsistent_total].every((value) => Number.isSafeInteger(value) && value >= 0)
              || meta.limit !== REPAIR_ORDERS_LIST_LIMIT || meta.returned !== items.length || meta.returned !== Math.min(meta.total, meta.limit)
              || typeof meta.has_more !== 'boolean' || meta.has_more !== (meta.total > meta.limit)
              || meta.status !== requestedStatus) {
            throw new Error('СПИСОК ЗАКАЗ-НАРЯДОВ НЕ ПОДТВЕРЖДЁН.');
          }
          renderRepairOrders(data, openModal);
        },
        onError: (error) => {
          state.repairOrdersLoadError = true;
          setRepairOrdersSearchLoading(false);
          setModalListError(
            els.repairOrdersMeta,
            els.repairOrdersList,
            'ОШИБКА ЗАГРУЗКИ СПИСКА ЗАКАЗ-НАРЯДОВ.',
            error.message,
          );
          els.repairOrdersMeta.hidden = false;
          els.repairOrdersMeta.setAttribute('aria-hidden', 'false');
          if (state.mobileLite && state.mobileView === 'repair-orders' && !state.mobileRepairOrderCardId) renderMobileRepairOrders();
        },
      });
    };

    function applyRepairOrdersSearch() {
      if (state.repairOrdersLoadTimer) window.clearTimeout(state.repairOrdersLoadTimer);
      invalidateRepairOrdersRequests();
      setRepairOrdersSearchLoading(true);
      renderRepairOrdersView();
      if (!String(state.repairOrdersQuery || '').trim()) {
        loadRepairOrders(false);
        return;
      }
      state.repairOrdersLoadTimer = window.setTimeout(() => {
        state.repairOrdersLoadTimer = null;
        loadRepairOrders(false);
      }, 1000);
    }

    function handleRepairOrdersSearchInput() {
      state.repairOrdersQuery = String(els.repairOrdersSearchInput?.value || '');
      applyRepairOrdersSearch();
    }

    function handleRepairOrdersSearchFieldClick(event) {
      const button = event.target.closest('[data-repair-orders-search-field]');
      if (!button) return;
      const nextField = normalizeRepairOrdersSearchField(button.dataset.repairOrdersSearchField);
      if (state.repairOrdersSearchField === nextField) return;
      if (state.repairOrdersLoadTimer) {
        window.clearTimeout(state.repairOrdersLoadTimer);
        state.repairOrdersLoadTimer = null;
      }
      state.repairOrdersSearchField = nextField;
      syncRepairOrdersLayout();
      if (String(state.repairOrdersQuery || '').trim()) {
        invalidateRepairOrdersRequests();
        setRepairOrdersSearchLoading(true);
        loadRepairOrders(false);
      } else {
        renderRepairOrdersView();
      }
    }

    function handleRepairOrdersSortChange() {
      if (state.repairOrdersLoadTimer) {
        window.clearTimeout(state.repairOrdersLoadTimer);
        state.repairOrdersLoadTimer = null;
      }
      setRepairOrdersSearchLoading(Boolean(String(state.repairOrdersQuery || '').trim()));
      state.repairOrdersSortBy = normalizeRepairOrdersSortBy(els.repairOrdersSortBy?.value);
      state.repairOrdersSortDir = normalizeRepairOrdersSortDir(els.repairOrdersSortDir?.value);
      loadRepairOrders(false);
    }

    function sortBoardCards(cards) {
      return (Array.isArray(cards) ? cards : []).slice().sort((left, right) =>
        ((left.position ?? 0) - (right.position ?? 0))
        || String(left.created_at || '').localeCompare(String(right.created_at || ''))
        || String(left.id || '').localeCompare(String(right.id || ''))
      );
    }

    function sortBoardColumns(columns) {
      return (Array.isArray(columns) ? columns : []).slice().sort((left, right) =>
        ((left.position ?? 0) - (right.position ?? 0))
        || String(left.label || '').localeCompare(String(right.label || ''), 'ru')
        || String(left.id || '').localeCompare(String(right.id || ''))
      );
    }

    function buildBoardCardsByColumn(snapshot) {
      const grouped = new Map();
      (snapshot?.cards || []).forEach((card) => {
        const columnId = String(card?.column || '').trim();
        if (!columnId) return;
        const bucket = grouped.get(columnId);
        if (bucket) bucket.push(card);
        else grouped.set(columnId, [card]);
      });
      grouped.forEach((bucket, columnId) => grouped.set(columnId, sortBoardCards(bucket)));
      return grouped;
    }

    function sortedCardsForBoardColumn(snapshot, columnId, cardsByColumn = null) {
      if (cardsByColumn instanceof Map) return cardsByColumn.get(columnId) || [];
      const cards = (snapshot?.cards || []).filter((card) => card.column === columnId);
      return sortBoardCards(cards);
    }

    function renderBoardColumnHtml(column, index, snapshot, cardsByColumn = null) {
      const cards = sortedCardsForBoardColumn(snapshot, column.id, cardsByColumn);
      if (column.id === PARTS_STORE_COLUMN_ID) {
        return '<section class="column column--parts-store" data-column-id="' + PARTS_STORE_COLUMN_ID + '" draggable="false" aria-label="Магазин автозапчастей">'
          + '<div class="column__head"><div class="column__title">' + escapeHtml(column.label) + '</div><div class="column__count">' + cards.length + '</div></div>'
          + '<div class="column__cards"></div>'
          + '<button class="btn" type="button" data-create-in="' + PARTS_STORE_COLUMN_ID + '">+ КАРТОЧКА</button>'
        + '</section>';
      }
      const tone = COLUMN_TONES[index % COLUMN_TONES.length];
      const toneStyle = '--column-tint:' + tone.tint + ';--column-head:' + tone.head + ';--column-edge:' + tone.edge + ';--column-empty:' + tone.empty + ';';
      const isReadyColumn = String(column.label || '').trim().toLowerCase() === READY_COLUMN_LABEL.toLowerCase();
      const isDeleteBlocked = isReadyColumn || cards.length > 0 || snapshot.columns.length <= 1;
      const deleteTitle = isReadyColumn
        ? 'Системную колонку готовых автомобилей нельзя удалить'
        : (cards.length > 0
        ? 'Сначала убери карточки из этого столбца'
        : (snapshot.columns.length <= 1 ? 'Последний столбец нельзя удалить' : 'Удалить пустой столбец'));
      const renameTitle = isReadyColumn ? 'Системную колонку готовых автомобилей нельзя переименовать' : 'Переименовать столбец';
      const deleteAttrs = isDeleteBlocked ? ' disabled' : '';
      const renameAttrs = isReadyColumn ? ' disabled data-system-column="ready"' : '';
      return '<section class="column" style="' + toneStyle + '" data-column-id="' + escapeHtml(column.id) + '" draggable="true"><div class="column__head" data-drag-column-handle="1"><div class="column__title">' + escapeHtml(column.label) + '</div><div class="column__head-actions"><button class="btn btn--ghost column__rename" type="button" data-rename-column="' + escapeHtml(column.id) + '" data-column-label="' + escapeHtml(column.label) + '" title="' + escapeHtml(renameTitle) + '" aria-label="' + escapeHtml(renameTitle) + '"' + renameAttrs + '>&#9998;</button><button class="btn btn--ghost column__delete" type="button" data-delete-column="' + escapeHtml(column.id) + '" data-column-label="' + escapeHtml(column.label) + '" data-card-count="' + cards.length + '" title="' + escapeHtml(deleteTitle) + '" aria-label="' + escapeHtml(deleteTitle) + '"' + deleteAttrs + '>&times;</button><div class="column__count">' + cards.length + '</div></div></div><div class="column__cards"></div><button class="btn" type="button" data-create-in="' + escapeHtml(column.id) + '">+ КАРТОЧКА</button></section>';
    }

    function renderExtraBoardColumnHtml(snapshot) {
      const cards = extraBoardColumnCards(snapshot);
      const emptyHtml = '<div class="empty">ПОДХОДЯЩИХ КАРТОЧЕК НЕТ.</div>';
      const settings = extraBoardColumnPreferences();
      const isDetached = settings.is_detached && !state.mobileLite;
      const scale = normalizeBoardScale(state.boardScale);
      const detachedClass = isDetached ? ' is-detached' : '';
      const detachedStyle = isDetached
        ? ' style="left:' + Math.round(settings.position.x * scale) + 'px;top:' + Math.round(settings.position.y * scale) + 'px;"'
        : '';
      const moveButton = isDetached
        ? '<button class="btn btn--ghost column--virtual__control column--virtual__move" type="button" data-extra-column-drag-handle="true" title="Перетащить колонку по рабочей области">ПЕРЕТАЩИТЬ</button>'
        : '';
      const toggleLabel = isDetached ? 'ВЕРНУТЬ' : 'ОТКРЕПИТЬ';
      return '<section class="column column--virtual' + detachedClass + '" data-virtual-column="extra" draggable="false" aria-label="ЛИЧНАЯ ДОПОЛНИТЕЛЬНАЯ КОЛОНКА"' + detachedStyle + '>'
        + '<div class="column__head"><div class="column__title">ДОП. КОЛОНКА</div><div class="column__head-actions">' + moveButton + '<button class="btn btn--ghost column--virtual__control" type="button" data-extra-column-detach-toggle="true">' + toggleLabel + '</button><div class="column__count">' + cards.length + '</div></div></div>'
        + '<div class="column__cards">' + (cards.length ? '' : emptyHtml) + '</div>'
      + '</section>';
    }

    function reconcileBoardCards(currentList, nextList, cards, variant = '') {
      if (!(state.boardRenderedCards instanceof WeakMap)) state.boardRenderedCards = new WeakMap();
      const previous = new Map(Array.from(currentList.children).map((node) => [node.dataset.cardId, node]));
      const models = cards.map((card) => {
        // Ordering and live timer visuals are updated in place. Keep the deadline and timer state.
        const {
          position, remaining_seconds, remaining_ratio, remaining_display,
          deadline_progress_ratio, deadline_progress_percent, deadline_progress_bucket,
          deadline_progress_step_percent, deadline_heat_color, deadline_heat_border_color,
          deadline_heat_ring_color, deadline_heat_glow_color, status, indicator, is_blinking,
          ...presentation
        } = card;
        if (!Number.isFinite(Date.parse(card.deadline_timestamp))) presentation.remaining_seconds = remaining_seconds;
        const signature = JSON.stringify([variant, presentation]);
        const node = previous.get(String(card.id));
        return { card, signature, node: node && state.boardRenderedCards.get(node) === signature ? node : null };
      });
      const changed = models.filter((model) => !model.node);
      if (changed.length) {
        const template = document.createElement('template');
        template.innerHTML = changed.map(({ card }) => renderBoardCardHtml(card, { virtual: Boolean(variant) })).join('');
        Array.from(template.content.children).forEach((node, index) => { changed[index].node = node; });
      }
      const desired = models.map(({ node, signature }) => {
        state.boardRenderedCards.set(node, signature);
        return node;
      });
      if (!cards.length) desired.push(...Array.from(nextList.children).filter((node) => !node.dataset.cardId));
      const retained = new Set(desired);
      Array.from(currentList.children).forEach((node) => { if (!retained.has(node)) node.remove(); });
      desired.forEach((node, index) => {
        if (currentList.children[index] !== node) currentList.insertBefore(node, currentList.children[index] || null);
      });
    }

    function reconcileBoardSection(currentSection, nextSection, cards) {
      const currentList = currentSection?.querySelector('.column__cards');
      const nextList = nextSection.querySelector('.column__cards');
      const variant = nextSection.dataset.virtualColumn ? JSON.stringify(extraBoardColumnPreferences()) : '';
      if (!currentSection || !currentList || !nextList) {
        if (nextList) reconcileBoardCards(nextList, nextList, cards, variant);
        return nextSection;
      }
      Array.from(currentSection.attributes).forEach((attr) => {
        if (!nextSection.hasAttribute(attr.name)) currentSection.removeAttribute(attr.name);
      });
      Array.from(nextSection.attributes).forEach((attr) => currentSection.setAttribute(attr.name, attr.value));
      const currentHead = currentSection.querySelector('.column__head');
      const nextHead = nextSection.querySelector('.column__head');
      if (currentHead && nextHead && !currentHead.isEqualNode(nextHead)) currentHead.replaceWith(nextHead);
      reconcileBoardCards(currentList, nextList, cards, variant);
      return currentSection;
    }

    function boardSectionSignature(column, index, snapshot, cardCount) {
      return JSON.stringify(column.id === PARTS_STORE_COLUMN_ID
        ? [column, state.boardScale, cardCount]
        : [column, index, snapshot.columns.length, cardCount]);
    }

    function renderBoardColumnById(columnId, cardsByColumn = null) {
      const snapshot = state.snapshot;
      if (!snapshot || !columnId) return false;
      if (state.mobileLite) {
        renderMobileShell({ skipRepairOrderList: true });
        return true;
      }
      const columnIndex = snapshot.columns.findIndex((column) => column.id === columnId);
      if (columnIndex < 0) return false;
      const currentSection = els.board.querySelector('[data-column-id="' + columnId + '"]');
      if (!currentSection) return false;
      const column = snapshot.columns[columnIndex];
      const visibleIndex = snapshot.columns.slice(0, columnIndex).filter((item) => item.id !== PARTS_STORE_COLUMN_ID).length;
      const template = document.createElement('template');
      template.innerHTML = renderBoardColumnHtml(column, visibleIndex, snapshot, cardsByColumn);
      const nextSection = template.content.firstElementChild;
      if (!nextSection) return false;
      const cards = sortedCardsForBoardColumn(snapshot, columnId, cardsByColumn);
      if (reconcileBoardSection(currentSection, nextSection, cards) !== currentSection) return false;
      if (!(state.boardRenderedSections instanceof WeakMap)) state.boardRenderedSections = new WeakMap();
      state.boardRenderedSections.set(currentSection, boardSectionSignature(column, visibleIndex, snapshot, cards.length));
      return true;
    }

    function renderBoard() {
      const perfToken = perfStart('renderBoard');
      const snapshot = state.snapshot;
      if (!snapshot) {
        perfEnd(perfToken, { skipped: true });
        return;
      }
      if (state.mobileLite) {
        renderMobileShell({ skipRepairOrderList: true });
        perfEnd(perfToken, { mobile: true, cards: snapshot.cards?.length || 0 });
        return;
      }
      const cardsByColumn = buildBoardCardsByColumn(snapshot);
      if (!(state.boardRenderedSections instanceof WeakMap)) state.boardRenderedSections = new WeakMap();
      const currentSections = new Map(Array.from(els.board.querySelectorAll(':scope > .column')).map((node) => [node.dataset.columnId || '__extra__', node]));
      const desired = snapshot.columns.filter((column) => column.id !== PARTS_STORE_COLUMN_ID).map((column, index) => {
        const cards = cardsByColumn.get(column.id) || [];
        return {
          key: column.id,
          cards,
          signature: boardSectionSignature(column, index, snapshot, cards.length),
          html: () => renderBoardColumnHtml(column, index, snapshot, cardsByColumn),
        };
      });
      if (extraBoardColumnIsOpen()) {
        const cards = extraBoardColumnCards(snapshot);
        desired.push({key: '__extra__', cards, signature: JSON.stringify([extraBoardColumnPreferences(), state.boardScale, cards.length]), html: () => renderExtraBoardColumnHtml(snapshot)});
      }
      if (partsStoreColumnIsOpen()) {
        const partsStoreColumn = snapshot.columns.find((column) => column.id === PARTS_STORE_COLUMN_ID);
        if (partsStoreColumn) {
          const cards = cardsByColumn.get(PARTS_STORE_COLUMN_ID) || [];
          desired.push({
            key: PARTS_STORE_COLUMN_ID,
            cards,
            signature: boardSectionSignature(partsStoreColumn, snapshot.columns.length - 1, snapshot, cards.length),
            html: () => renderBoardColumnHtml(partsStoreColumn, snapshot.columns.length - 1, snapshot, cardsByColumn),
          });
        }
      }
      const desiredKeys = new Set(desired.map((item) => item.key));
      currentSections.forEach((node, key) => { if (!desiredKeys.has(key)) node.remove(); });
      desired.forEach((item, index) => {
        let node = currentSections.get(item.key);
        if (!node || state.boardRenderedSections.get(node) !== item.signature) {
          const template = document.createElement('template');
          template.innerHTML = item.html();
          node = reconcileBoardSection(node, template.content.firstElementChild, item.cards);
          state.boardRenderedSections.set(node, item.signature);
        } else {
          const currentList = node.querySelector('.column__cards');
          if (currentList) {
            const variant = node.dataset.virtualColumn ? JSON.stringify(extraBoardColumnPreferences()) : '';
            reconcileBoardCards(currentList, currentList, item.cards, variant);
          }
        }
        if (els.board.children[index] !== node) els.board.insertBefore(node, els.board.children[index] || null);
      });
      if (!els.board.querySelector('.board-add-column')) els.board.insertAdjacentHTML('beforeend', '<button class="board-add-column" type="button" data-create-column="true" title="Добавить столбец" aria-label="Добавить столбец">+</button>');
      if (!els.board.querySelector('#stickyLayer')) els.board.insertAdjacentHTML('beforeend', '<div class="sticky-layer" id="stickyLayer"></div>');
      els.stickyLayer = els.board.querySelector('#stickyLayer');
      renderStickies();
      renderMobileShell();
      perfEnd(perfToken, { cards: snapshot.cards?.length || 0, columns: snapshot.columns?.length || 0 });
    }

    function setTab(name) {
      const nextName = name;
      state.currentTab = nextName;
      document.querySelectorAll('[data-tab]').forEach((button) => button.classList.toggle('is-active', button.dataset.tab === nextName));
      document.querySelectorAll('[data-panel]').forEach((panel) => panel.classList.toggle('hidden', panel.dataset.panel !== nextName));
      loadActiveCardTab(nextName);
    }

    function focusCardModalInitialControl() {
      if (!els.cardModal?.classList.contains('is-open')) return;
      if (state.currentTab !== 'overview') return;
      if (els.cardModal.contains(document.activeElement) && document.activeElement !== document.body) return;
      els.cardVehicle?.focus({ preventScroll: true });
    }

    function openCardModal(card, { cardIsFull = true } = {}) {
      if (!prepareDesktopCardWorkspace()) return false;
      const openingShell = state.cardOpeningShell;
      if (openingShell) {
        state.cardOpeningShell = null;
        delete els.cardModal.dataset.cardLoading;
      }
      state.cardEditingGeneration = (state.cardEditingGeneration || 0) + 1;
      applyCardModalState(card, { cardIsFull });
      setTab('overview');
      if (!openingShell) pushModal('card', els.cardModal);
      requestAnimationFrame(() => {
        syncCardSaveDirtyState();
        syncCardDescriptionHeight();
        focusCardModalInitialControl();
      });
    }

    function closeCardModal() {
      if (state.cardClientCreateSaving) { setStatus('ДОЖДИТЕСЬ СОЗДАНИЯ КЛИЕНТА.', true); return false; }
      if (state.repairOrderMutationRequest || state.inventoryMaterialSaving) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ЗАКАЗ-НАРЯДОМ.', false);
        return false;
      }
      if (state.cardFilesMutationRequest) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИИ С ФАЙЛАМИ.', false);
        return false;
      }
      if (state.cardSaveInFlight) {
        setStatus('СОХРАНЯЮ КАРТОЧКУ. ЗАКРОЮ ПОСЛЕ СОХРАНЕНИЯ.', false);
        return false;
      }
      if (!closeRepairOrderModal()) return false;
      if (!closeCardClientCreateModal()) return false;
      clearFilePreview({ sync: false });
      popModal('card');
      resetCardModalState();
      stopCardCleanupPolling();
      return true;
    }
    window.__closeCardModal = closeCardModal;

    function bindDirectCardModalCloseButtons() {
      [els.cardModalCloseButtonTop, els.cardModalCloseButtonBottom].forEach((button) => {
        if (!(button instanceof HTMLElement)) return;
        button.addEventListener('click', (event) => {
          event.preventDefault();
          event.stopPropagation();
          closeCardModal();
        });
      });
    }

    function cardUpdatedAtMs(value) {
      const parsed = Date.parse(String(value || '').trim());
      return Number.isFinite(parsed) ? parsed : 0;
    }

    function pruneCardSeenSuppressions(nowMs = Date.now()) {
      for (const [cardId, suppression] of state.cardSeenSuppressions.entries()) {
        const suppressedAtMs = finiteNonNegativeNumber(suppression?.suppressed_at_ms);
        if (!suppressedAtMs || nowMs - suppressedAtMs > CARD_SEEN_SUPPRESSION_TTL_MS) {
          state.cardSeenSuppressions.delete(cardId);
        }
      }
    }

    function recordCardSeenSuppression(cardId, updatedAt = '', { confirmed = false } = {}) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      pruneCardSeenSuppressions();
      const currentCard = snapshotCardById(normalizedCardId);
      const previous = state.cardSeenSuppressions.get(normalizedCardId);
      const sameVersion = previous?.updated_at === String(updatedAt || '').trim();
      state.cardSeenSuppressions.set(normalizedCardId, {
        updated_at: String(updatedAt || '').trim(),
        suppressed_at_ms: Date.now(),
        generation: state.viewerStateGeneration,
        session: state.operatorSessionToken,
        pending: !confirmed,
        is_unread: Boolean(currentCard?.is_unread || (sameVersion && previous.is_unread)),
        has_unseen_update: Boolean(currentCard?.has_unseen_update || (sameVersion && previous.has_unseen_update)),
      });
    }

    function isNewerCardRevision(card, previous) {
      const incomingUpdatedAt = String(card?.updated_at || '').trim();
      const previousUpdatedAt = String(previous?.updated_at || '').trim();
      if (incomingUpdatedAt === previousUpdatedAt) return false;
      const incomingMs = cardUpdatedAtMs(incomingUpdatedAt);
      const previousMs = cardUpdatedAtMs(previousUpdatedAt);
      if (incomingMs && previousMs) {
        if (incomingMs !== previousMs) return incomingMs > previousMs;
        // Server revisions include microseconds. Date.parse keeps only milliseconds.
        const micros = value => (value.match(/\.\d{3}(\d{1,3})/)?.[1] || '').padEnd(3, '0');
        return micros(incomingUpdatedAt) > micros(previousUpdatedAt);
      }
      if (incomingUpdatedAt && previousUpdatedAt) return incomingUpdatedAt > previousUpdatedAt;
      return false;
    }

    function applyCardSeenSuppression(card) {
      const cardId = String(card?.id || '').trim();
      if (!cardId) return card;
      pruneCardSeenSuppressions();
      const suppression = state.cardSeenSuppressions.get(cardId);
      if (!suppression) return card;
      if (suppression.generation !== state.viewerStateGeneration || suppression.session !== state.operatorSessionToken) {
        state.cardSeenSuppressions.delete(cardId);
        return card;
      }
      if (isNewerCardRevision(card, suppression)) {
        state.cardSeenSuppressions.delete(cardId);
        return card;
      }
      if (!card.is_unread && !card.has_unseen_update) return card;
      return { ...card, is_unread: false, has_unseen_update: false };
    }

    function applyCardSeenSuppressionsToCards(cards) {
      if (!Array.isArray(cards)) return cards;
      return cards.map((card) => applyCardSeenSuppression(card));
    }

    function applyCardSeenSuppressionsToSnapshot(snapshot) {
      if (!snapshot || typeof snapshot !== 'object') return snapshot;
      return {
        ...snapshot,
        cards: applyCardSeenSuppressionsToCards(snapshot.cards),
      };
    }

    async function refreshSnapshot(showSuccess = false, { retryRead = true } = {}) {
      return perfMeasureAsync('refreshSnapshot', async () => {
        const viewerStateGeneration = state.viewerStateGeneration;
        const operatorSessionToken = state.operatorSessionToken;
        const isCurrent = () => viewerStateGeneration === state.viewerStateGeneration
          && operatorSessionToken === state.operatorSessionToken;
        if (state.refreshInFlight) {
          const pending = state.refreshInFlight;
          await pending;
          if (!showSuccess || !isCurrent()) return;
        }

        const boardMutationGeneration = state.boardMutationGeneration;
        let refreshPromise = null;
        refreshPromise = (async () => {
          try {
            if (!state.snapshot || els.statusLine?.dataset.connection === 'offline') showConnectionPendingStatus();
            const data = await api('/api/get_board_snapshot?compact=1&include_archive=0', { retryRead });
            if (!isCurrent()
              || boardMutationGeneration !== state.boardMutationGeneration
              || state.boardMoveRequest) return;
            const nextRevision = data?.meta?.revision;
            if (![data?.columns, data?.cards, data?.archive, data?.stickies].every(Array.isArray)
              || !data.settings || typeof data.settings !== 'object' || Array.isArray(data.settings)
              || typeof nextRevision !== 'string' || !nextRevision) {
              throw new Error('СНИМОК ДОСКИ НЕ ПОДТВЕРЖДЁН.');
            }
            const nextSnapshot = applyCardSeenSuppressionsToSnapshot(data);
            const boardChanged = state.lastSnapshotRevision !== nextRevision;
            state.snapshot = nextSnapshot;
            applyBoardScalePreference({ fallbackValue: state.snapshot?.settings?.board_scale ?? 1, syncInput: true, persistFallback: true });
            if (boardChanged) {
              renderBoard();
              primeBoardViewport();
            }
            state.lastSnapshotRevision = nextRevision;
            if (els.archiveModal.classList.contains('is-open')) {
              await loadArchive(false, { force: true });
            }
            if (!isCurrent()) return;
            if (els.gptWallModal.classList.contains('is-open')) await loadGptWall(false);
            if (isCurrent()) updateSnapshotStatusLine({ showSuccess });
          } catch (error) {
            if (isCurrent()) setStatus(error.message, true, '', 'snapshot');
          } finally {
            if (state.refreshInFlight === refreshPromise) state.refreshInFlight = null;
          }
        })();

        state.refreshInFlight = refreshPromise;
        return refreshPromise;
      });
    }

    async function refreshSnapshotRevision({ watch = false } = {}) {
      if (!state.operatorSessionToken) return null;
      const pending = state.snapshotRevisionRequest;
      if (pending?.isCurrent()) return pending.promise;
      const viewer = captureViewerRequestContext();
      const previousRevision = state.lastSnapshotRevision;
      const mutationGeneration = state.boardMutationGeneration;
      const request = { isCurrent: viewer.isCurrent };
      request.promise = perfMeasureAsync('refreshSnapshotRevision', async () => {
        try {
          if (!previousRevision) {
            await refreshSnapshot(false, { retryRead: false });
            return;
          }
          if (els.statusLine?.dataset.connection === 'offline') showConnectionPendingStatus();
          const suffix = watch ? '&wait_revision=' + encodeURIComponent(previousRevision) : '';
          const data = await api('/api/get_board_revision?compact=1&include_archive=0' + suffix, { retryRead: false });
          if (watch && viewer.isCurrent()) state.snapshotWatchSupported = data?.meta?.watch_supported === true;
          if (!viewer.isCurrent()
            || previousRevision !== state.lastSnapshotRevision
            || mutationGeneration !== state.boardMutationGeneration) return;
          const nextRevision = String(data?.revision || data?.meta?.revision || '');
          if (!nextRevision || nextRevision !== String(previousRevision)) {
            // Leave the old revision in place for the next modal or board poll.
            if (watch && (document.hidden || hasOpenWorkspaceModal())) return;
            await refreshSnapshot(false, { retryRead: false });
            return;
          }
          updateSnapshotStatusLine();
        } catch (error) {
          if (watch && viewer.isCurrent()) state.snapshotWatchSupported = false;
          if (viewer.isCurrent() && previousRevision === state.lastSnapshotRevision
            && mutationGeneration === state.boardMutationGeneration) setStatus(error.message, true, '', 'snapshot');
        }
      }).finally(() => {
        if (state.snapshotRevisionRequest === request) state.snapshotRevisionRequest = null;
      });
      state.snapshotRevisionRequest = request;
      return request.promise;
    }

    function snapshotCardById(cardId) {
      if (!cardId) return null;
      const cards = state.snapshot?.cards || [];
      const archive = state.archiveCards || [];
      return cards.find((card) => card.id === cardId) || archive.find((card) => card.id === cardId) || null;
    }

    function cacheFullCard(card) {
      const cardId = String(card?.id || '').trim();
      if (!cardId) return null;
      const previous = state.fullCardCache.get(cardId);
      if (!Array.isArray(card.read_warnings) && previous?.client_id === card.client_id
        && previous?.client_vehicle_id === card.client_vehicle_id && Array.isArray(previous?.read_warnings)) {
        card = { ...card, read_warnings: previous.read_warnings.slice() };
      }
      state.fullCardCache.delete(cardId);
      state.fullCardCache.set(cardId, card);
      while (state.fullCardCache.size > FULL_CARD_CACHE_LIMIT) {
        state.fullCardCache.delete(state.fullCardCache.keys().next().value);
      }
      return card;
    }

    function renderCardLinkWarning(card, warning = els.cardLinkWarning) {
      if (!warning) return;
      const unavailable = Array.isArray(card?.read_warnings)
        && card.read_warnings.includes('client_vehicle_link_unavailable');
      warning.classList.toggle('hidden', !unavailable);
      warning.textContent = unavailable
        ? 'Связь карточки с автомобилем клиента не найдена. Перед оформлением проверьте привязку автомобиля.'
        : '';
    }

    async function fetchFullCard(cardId, expectedUpdatedAt = '') {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return null;
      const isFullCard = (card) => card?.id === normalizedCardId && mobileCardHasRequiredFields(card);
      const cachedCard = state.fullCardCache.get(normalizedCardId);
      const normalizedExpectedUpdatedAt = String(expectedUpdatedAt || '').trim();
      if (!repairOrderNeedsVerification(normalizedCardId)
        && isFullCard(cachedCard) && normalizedExpectedUpdatedAt
        && String(cachedCard.updated_at || '').trim() === normalizedExpectedUpdatedAt) return cacheFullCard(cachedCard);
      const pending = repairOrderNeedsVerification(normalizedCardId)
        ? null
        : state.cardFetchInFlight.get(normalizedCardId);
      const viewerStateGeneration = state.viewerStateGeneration;
      if (pending) {
        if (pending.expectedUpdatedAt === normalizedExpectedUpdatedAt) return pending;
        await pending;
        if (viewerStateGeneration !== state.viewerStateGeneration) return null;
        return fetchFullCard(normalizedCardId, normalizedExpectedUpdatedAt);
      }
      let request = null;
      request = readCardForOpen(normalizedCardId, () => viewerStateGeneration === state.viewerStateGeneration
        && state.cardFetchInFlight.get(normalizedCardId) === request)
        .then((data) => {
          if (viewerStateGeneration !== state.viewerStateGeneration) return null;
          if (!isFullCard(data?.card)) {
            const newer = state.cardFetchInFlight.get(normalizedCardId);
            if (newer && newer !== request) return newer;
            const current = state.fullCardCache.get(normalizedCardId);
            if (newer !== request && current && current !== cachedCard && isFullCard(current)) return current;
            throw new Error('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ КАРТОЧКУ.');
          }
          const card = applyCardSeenSuppression({
            ...data.card, read_warnings: Array.isArray(data.read_warnings) ? data.read_warnings.slice() : [],
          });
          const newer = state.cardFetchInFlight.get(normalizedCardId);
          if (newer === request) return cacheFullCard(card);
          if (newer) return newer;
          const current = state.fullCardCache.get(normalizedCardId);
          if (current && current !== cachedCard) {
            if (!isFullCard(current)) throw new Error('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ КАРТОЧКУ.');
            return current;
          }
          return card;
        })
        .finally(() => {
          if (state.cardFetchInFlight.get(normalizedCardId) === request) {
            state.cardFetchInFlight.delete(normalizedCardId);
          }
        });
      state.cardFetchInFlight.set(normalizedCardId, request);
      request.expectedUpdatedAt = normalizedExpectedUpdatedAt;
      return request;
    }

    async function readCardForOpen(normalizedCardId, isCurrent) {
      // A board refresh can overtake a slow GET. Retry once before showing or caching the older card.
      const read = () => api('/api/get_card?include_attachment_status=0&card_id=' + encodeURIComponent(normalizedCardId));
      const outdated = (card) => card?.id === normalizedCardId && isCurrent()
        && isNewerCardRevision(snapshotCardById(normalizedCardId), card);
      const data = await read();
      if (!outdated(data?.card)) return data;
      const fresh = await read();
      if (outdated(fresh?.card)) throw new Error('КАРТОЧКА ИЗМЕНИЛАСЬ. ОТКРОЙТЕ ЕЁ ПОВТОРНО.');
      return fresh;
    }

    function boardCardElementsById(cardId) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return [];
      return Array.from(els.board?.querySelectorAll('.card[data-card-id="' + CSS.escape(normalizedCardId) + '"]') || []);
    }

    function replaceBoardCardElement(nextCard) {
      const currentCards = boardCardElementsById(nextCard?.id);
      if (!currentCards.length) return false;
      currentCards.forEach((currentCard) => {
        const template = document.createElement('template');
        template.innerHTML = renderBoardCardHtml(nextCard, { virtual: currentCard.dataset.virtualCard === 'true' });
        const nextCardElement = template.content.firstElementChild;
        if (nextCardElement) currentCard.replaceWith(nextCardElement);
      });
      return true;
    }

    function updateSnapshotStatusLine({ showSuccess = false } = {}) {
      const data = state.snapshot;
      if (!data) return;
      // A background read cannot resolve a rejected edit or an unfinished client link.
      // Still show reconnects and explicit refresh results.
      const status = els.statusLine?.dataset;
      if (!showSuccess && status?.connection === 'online' && status.source !== 'snapshot'
        && (status.tone === 'error' || status.source === 'client-link') && hasOpenWorkspaceModal()) return;
      setStatus(
        showSuccess
          ? ('ДОСКА ОБНОВЛЕНА · ' + new Date().toLocaleTimeString('ru-RU'))
          : 'СЕРВЕР АКТИВЕН',
        false,
      );
    }

    function applyArchivedCardPatch(nextCard) {
      if (!nextCard?.id || !Array.isArray(state.snapshot?.cards)) return false;
      const suppressedNextCard = applyCardSeenSuppression(nextCard);
      const previousCard = snapshotCardById(suppressedNextCard.id);
      state.snapshot.cards = state.snapshot.cards.filter((card) => card.id !== suppressedNextCard.id);
      if (Array.isArray(state.archiveCards)) {
        state.archiveCards = state.archiveCards.filter((card) => card.id !== suppressedNextCard.id);
      }
      if (suppressedNextCard.archived) {
        if (state.archiveLoaded) {
          state.archiveCards = [suppressedNextCard].concat(state.archiveCards).slice(0, ARCHIVE_PREVIEW_LIMIT);
        }
      } else {
        state.snapshot.cards = state.snapshot.cards.concat(suppressedNextCard);
      }
      if (state.activeCard?.id === suppressedNextCard.id) state.activeCard = suppressedNextCard.archived ? null : suppressedNextCard;
      if (extraBoardColumnIsOpen()) {
        renderBoard();
        if (els.archiveModal.classList.contains('is-open')) renderArchive();
        updateSnapshotStatusLine();
        return true;
      }
      const affectedColumnId = String((suppressedNextCard.column || previousCard?.column || '')).trim();
      if (affectedColumnId) {
        const cardsByColumn = buildBoardCardsByColumn(state.snapshot);
        if (!renderBoardColumnById(affectedColumnId, cardsByColumn)) renderBoard();
      } else {
        renderBoard();
      }
      if (els.archiveModal.classList.contains('is-open')) renderArchive();
      updateSnapshotStatusLine();
      return true;
    }

    function applyStickySnapshot(stickies) {
      if (!Array.isArray(state.snapshot?.stickies) || !Array.isArray(stickies)) return false;
      state.snapshot.stickies = stickies;
      renderStickies();
      return true;
    }

    function replaceSnapshotCard(nextCard) {
      if (!nextCard?.id) return;
      const suppressedNextCard = applyCardSeenSuppression(nextCard);
      const previousCard = snapshotCardById(suppressedNextCard.id);
      if (Array.isArray(state.snapshot?.cards)) {
        state.snapshot.cards = state.snapshot.cards.map((card) => card.id === suppressedNextCard.id ? suppressedNextCard : card);
      }
      if (Array.isArray(state.archiveCards)) {
        state.archiveCards = state.archiveCards.map((card) => card.id === suppressedNextCard.id ? suppressedNextCard : card);
      }
      if (state.activeCard?.id === suppressedNextCard.id) state.activeCard = suppressedNextCard;
      const archiveOpen = els.archiveModal.classList.contains('is-open');
      const touchesArchive = previousCard?.archived || suppressedNextCard.archived;
      if (extraBoardColumnIsOpen()) {
        if (archiveOpen && touchesArchive) renderArchive();
        renderBoard();
        return;
      }
      if (archiveOpen && touchesArchive) renderArchive();
      if (!previousCard || previousCard.archived || suppressedNextCard.archived) {
        renderBoard();
        if (archiveOpen && !touchesArchive) renderArchive();
        return;
      }
      const previousColumnId = String(previousCard.column || '').trim();
      const nextColumnId = String(suppressedNextCard.column || '').trim();
      if (previousColumnId && previousColumnId === nextColumnId) {
        const previousPosition = finiteNumber(previousCard.position, NaN);
        const nextPosition = finiteNumber(suppressedNextCard.position, NaN);
        const samePosition = previousPosition === nextPosition || (Number.isNaN(previousPosition) && Number.isNaN(nextPosition));
        if (samePosition && replaceBoardCardElement(suppressedNextCard)) return;
        const cardsByColumn = buildBoardCardsByColumn(state.snapshot);
        if (!renderBoardColumnById(previousColumnId, cardsByColumn)) renderBoard();
        return;
      }
      const cardsByColumn = buildBoardCardsByColumn(state.snapshot);
      const renderedPrevious = previousColumnId ? renderBoardColumnById(previousColumnId, cardsByColumn) : false;
      const renderedNext = nextColumnId ? renderBoardColumnById(nextColumnId, cardsByColumn) : false;
      if (!renderedPrevious || !renderedNext) renderBoard();
    }

    function boardCardFromFullCard(card) {
      if (!card?.id) return card;
      const preview = stripDescriptionFormatting(card.description_preview || card.board_summary || card.description || '');
      return {
        ...card,
        description: preview,
        description_preview: preview,
        board_summary: card.board_summary || preview,
      };
    }

    function applySavedCardLocalPatch(card, { cardIsFull = true, payload = null } = {}) {
      if (!card?.id || !Array.isArray(state.snapshot?.cards)) return false;
      const suppressedCard = applyCardSeenSuppression(card);
      if (cardIsFull) cacheFullCard(suppressedCard);
      else state.fullCardCache.delete(String(suppressedCard.id || '').trim());
      const previousCard = snapshotCardById(suppressedCard.id);
      const draftTags = Array.isArray(payload?.tags) ? normalizeDraftTags(payload.tags) : null;
      const draftDescription = payload && Object.hasOwn(payload, 'description')
        ? String(payload.description || '')
        : String(previousCard?.description || '');
      const descriptionChanged = payload && Object.hasOwn(payload, 'description')
        && draftDescription !== String(state.activeCard?.description || '');
      const descriptionPreview = stripDescriptionFormatting(draftDescription).slice(0, 480).trim();
      const patchCard = cardIsFull ? suppressedCard : {
        ...previousCard,
        ...suppressedCard,
        description: descriptionPreview,
        description_preview: descriptionPreview,
        board_summary: descriptionChanged ? '' : String(previousCard?.board_summary || ''),
        tags: draftTags ? draftTags.map((tag) => tag.label) : (previousCard?.tags || []),
        tag_items: draftTags || previousCard?.tag_items || [],
      };
      const nextCard = boardCardFromFullCard(patchCard);
      if (previousCard) {
        replaceSnapshotCard(nextCard);
        updateSnapshotStatusLine({ showSuccess: true });
        return true;
      }
      if (nextCard.archived) return false;
      state.snapshot.cards = state.snapshot.cards.concat(nextCard);
      if (extraBoardColumnIsOpen()) {
        renderBoard();
        updateSnapshotStatusLine({ showSuccess: true });
        return true;
      }
      const cardsByColumn = buildBoardCardsByColumn(state.snapshot);
      const columnId = String(nextCard.column || '').trim();
      if (!columnId || !renderBoardColumnById(columnId, cardsByColumn)) renderBoard();
      updateSnapshotStatusLine({ showSuccess: true });
      return true;
    }

    function clearUnreadHoverTimer(cardId) {
      if (!cardId) return;
      const timerId = state.unreadHoverTimers.get(cardId);
      if (timerId) {
        clearTimeout(timerId);
        state.unreadHoverTimers.delete(cardId);
      }
    }

    function markCardSeenOptimistically(cardId) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return false;
      clearUnreadHoverTimer(normalizedCardId);
      if (hasConfirmedCardSeenReceipt(normalizedCardId)) return false;
      const currentCard = snapshotCardById(normalizedCardId);
      const cardElements = boardCardElementsById(normalizedCardId);
      const suppressionUpdatedAt = currentCard?.updated_at || (state.activeCard?.id === normalizedCardId ? state.activeCard.updated_at : '');
      const hadMarker = Boolean(
        currentCard?.is_unread
        || currentCard?.has_unseen_update
        || cardElements.some((cardElement) => cardElement.querySelector('.card__unread-badge, .card__updated-badge'))
      );
      recordCardSeenSuppression(normalizedCardId, suppressionUpdatedAt);
      if (currentCard) {
        currentCard.is_unread = false;
        currentCard.has_unseen_update = false;
      }
      if (state.activeCard?.id === normalizedCardId) {
        state.activeCard.is_unread = false;
        state.activeCard.has_unseen_update = false;
      }
      cardElements.forEach((cardElement) => {
        cardElement.dataset.unread = 'false';
        cardElement.dataset.updatedUnseen = 'false';
        cardElement.querySelectorAll('.card__unread-badge, .card__updated-badge').forEach((badge) => badge.remove());
      });
      return hadMarker;
    }

    function cancelDeferredCardSeen(cardId) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return false;
      const timerId = state.unreadSeenDeferredTimers.get(normalizedCardId);
      if (!timerId) return false;
      window.clearTimeout(timerId);
      state.unreadSeenDeferredTimers.delete(normalizedCardId);
      return true;
    }

    function deferCardSeen(cardId, { force = false, delayMs = 500, expectedUpdatedAt = '' } = {}) {
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return;
      cancelDeferredCardSeen(normalizedCardId);
      const safeDelayMs = Number.isFinite(delayMs) ? Math.max(0, Math.round(delayMs)) : 500;
      const timerId = window.setTimeout(() => {
        if (state.unreadSeenDeferredTimers.get(normalizedCardId) !== timerId) return;
        state.unreadSeenDeferredTimers.delete(normalizedCardId);
        markCardSeen(normalizedCardId, { force, expectedUpdatedAt });
      }, safeDelayMs);
      state.unreadSeenDeferredTimers.set(normalizedCardId, timerId);
    }

    // @include card_seen_state.js

    function scheduleCardSeen(cardId) {
      if (!cardId) return;
      const currentCard = snapshotCardById(cardId);
      if (!currentCard || (!currentCard.is_unread && !currentCard.has_unseen_update)) return;
      if (state.unreadSeenInFlight.has(cardId)) return;
      clearUnreadHoverTimer(cardId);
      const delayMs = currentCard.has_unseen_update && !currentCard.is_unread ? CARD_UPDATED_HOVER_DELAY_MS : CARD_UNREAD_HOVER_DELAY_MS;
      const expectedUpdatedAt = currentCard.updated_at;
      const timerId = setTimeout(() => {
        state.unreadHoverTimers.delete(cardId);
        markCardSeen(cardId, { expectedUpdatedAt });
      }, delayMs);
      state.unreadHoverTimers.set(cardId, timerId);
    }

    function stopSnapshotPolling() {
      state.snapshotPollGeneration += 1;
      window.clearTimeout(state.pollHandle);
      window.clearTimeout(state.cashboxNotificationPollHandle);
      state.pollHandle = null;
      state.cashboxNotificationPollHandle = null;
    }

    function hasOpenWorkspaceModal() {
      if (state.mobileLite && state.mobileView !== 'board') return true;
      const workspaceKeys = [
        'card',
        'archive',
        'repair-orders',
        'clients',
        'shared-files',
        'inventory',
        'cashboxes',
        'cashbox-journal',
        'cashbox-transfer',
        'employees',
        'employeeSalary',
        'wall',
        'settings',
        'sticky',
        'repair-order',
        'repair-order-payments',
        'operator-profile',
        'operator-admin',
      ];
      return state.modalStack.some((entry) => workspaceKeys.includes(entry?.key))
        || workspaceKeys.some((key) => modalElementForKey(key)?.classList.contains('is-open'));
    }

    function snapshotPollIntervalMs() {
      if (hasOpenWorkspaceModal()) return SNAPSHOT_POLL_MODAL_INTERVAL_MS;
      return SNAPSHOT_POLL_INTERVAL_MS;
    }

    function resumeActiveBoardPoll() {
      // The profile opens during sign-in. Its 15-second timer must not survive
      // a return to the board. Never postpone an earlier poll or restart an
      // in-flight read, and leave the notification timer independent.
      if (!state.operatorSessionToken || state.pollHandle == null || document.hidden) return;
      const delay = state.snapshotWatchSupported === false ? SNAPSHOT_POLL_INTERVAL_MS : SNAPSHOT_WATCH_DELAY_MS;
      if (state.snapshotPollDueAt - Date.now() <= delay || hasOpenWorkspaceModal()) return;
      window.clearTimeout(state.pollHandle);
      scheduleNextSnapshotPoll(state.snapshotPollGeneration, captureViewerRequestContext());
    }

    function scheduleNextSnapshotPoll(generation, viewer) {
      if (generation !== state.snapshotPollGeneration || !viewer.isCurrent()) return;
      const interval = snapshotPollIntervalMs();
      const active = interval === SNAPSHOT_POLL_INTERVAL_MS;
      const delay = active && state.snapshotWatchSupported !== false ? SNAPSHOT_WATCH_DELAY_MS : interval;
      state.snapshotPollDueAt = Date.now() + delay;
      state.pollHandle = window.setTimeout(async () => {
        if (generation !== state.snapshotPollGeneration || !viewer.isCurrent()) return;
        state.pollHandle = null;
        void refreshOperatorProfileIfDue();
        try {
          if (active) {
            if (document.hidden || hasOpenWorkspaceModal()) return;
            await refreshSnapshotRevision({ watch: true });
          } else {
            await refreshSnapshotRevision();
          }
        } finally {
          scheduleNextSnapshotPoll(generation, viewer);
        }
      }, delay);
    }

    function scheduleNextCashboxNotificationPoll(generation, viewer) {
      if (generation !== state.snapshotPollGeneration || !viewer.isCurrent() || document.hidden) return;
      state.cashboxNotificationPollHandle = window.setTimeout(async () => {
        if (generation !== state.snapshotPollGeneration || !viewer.isCurrent() || document.hidden) return;
        state.cashboxNotificationPollHandle = null;
        try {
          await refreshCashboxNotification();
        } finally {
          scheduleNextCashboxNotificationPoll(generation, viewer);
        }
      }, snapshotPollIntervalMs());
    }

    function startSnapshotPolling() {
      stopSnapshotPolling();
      if (perfEnabled() || document.hidden || !state.operatorSessionToken) return;
      const generation = state.snapshotPollGeneration;
      const viewer = captureViewerRequestContext();
      scheduleNextSnapshotPoll(generation, viewer);
      scheduleNextCashboxNotificationPoll(generation, viewer);
    }

    function handleSnapshotVisibilityChange() {
      startSnapshotPolling();
      if (perfEnabled() || document.hidden || !state.operatorSessionToken) return;
      void refreshSnapshotRevision();
      void refreshOperatorProfileIfDue({ force: true });
      void refreshCashboxNotification();
    }

    function cardJournalLoadKey(cardId, limit = state.cardJournalLimit) {
      return String(cardId || '').trim() + ':' + Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(1, finiteNumber(limit, CARD_JOURNAL_INITIAL_LIMIT)));
    }

    function cardJournalRequestUrl(cardId, limit = state.cardJournalLimit) {
      const safeLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(1, finiteNumber(limit, CARD_JOURNAL_INITIAL_LIMIT)));
      return '/api/get_card_log?card_id=' + encodeURIComponent(cardId) + '&compact=1&limit=' + safeLimit;
    }

    function handleCardJournalLoadMore(trigger) {
      const nextLimit = Math.min(CARD_JOURNAL_MAX_LIMIT, Math.max(1, finiteNumber(trigger?.dataset?.cardJournalLoadMore)));
      if (!nextLimit || nextLimit <= state.cardJournalLimit) return;
      state.cardJournalLimit = nextLimit;
      state.cardJournalLoadedFor = '';
      loadActiveCardTab('journal');
    }

    function loadActiveCardTab(tabName) {
      const cardId = String(state.activeCard?.id || '').trim();
      if (tabName === 'files') {
        if (state.cardJournalRequest) {
          state.cardJournalRequest = null;
          state.cardJournalLoadedFor = '';
        }
        renderActiveCardFiles();
        return;
      }
      if (tabName !== 'journal') {
        if (state.cardJournalRequest) {
          state.cardJournalRequest = null;
          state.cardJournalLoadedFor = '';
        }
        return;
      }
      if (!cardId) {
        state.cardJournalRequest = null;
        renderLogs([]);
        return;
      }
      const loadKey = cardJournalLoadKey(cardId);
      if (state.cardJournalLoadedFor === loadKey) return;
      state.cardJournalLoadedFor = loadKey;
      els.logList.className = 'card-journal-text';
      els.logList.textContent = 'Загрузка журнала...';
      loadLogs(cardId, state.cardJournalLimit);
    }

    async function loadLogs(cardId, limit = state.cardJournalLimit) {
      const perfToken = perfStart('loadLogs');
      const loadKey = cardJournalLoadKey(cardId, limit);
      const request = {};
      state.cardJournalRequest = request;
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const cardEditingGeneration = state.cardEditingGeneration || 0;
      const cardHydrationSeq = state.cardHydrationSeq;
      const normalizedCardId = String(cardId || '').trim();
      const isCurrent = () => state.cardJournalRequest === request
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken
        && (state.cardEditingGeneration || 0) === cardEditingGeneration
        && state.cardHydrationSeq === cardHydrationSeq
        && state.currentTab === 'journal'
        && String(state.activeCard?.id || '').trim() === normalizedCardId
        && state.cardJournalLoadedFor === loadKey;
      try {
        const data = await api(cardJournalRequestUrl(cardId, limit));
        if (!isCurrent()) return null;
        renderLogs(data);
        return data;
      } catch (error) {
        if (!isCurrent()) return null;
        state.cardJournalLoadedFor = '';
        renderLogs({
          events: [{
            message: error.message,
            timestamp: new Date().toISOString(),
            actor_name: 'СИСТЕМА',
            source: 'ui',
            action: 'journal_error',
            details: {},
          }],
          meta: {
            card_heading: 'ЖУРНАЛ КАРТОЧКИ',
            card_short_id: '',
          },
        });
      } finally {
        if (state.cardJournalRequest === request) state.cardJournalRequest = null;
        perfEnd(perfToken, { card_id: cardId || '', limit: limit || CARD_JOURNAL_INITIAL_LIMIT });
      }
    }

    async function openCardById(cardId, options) {
      try {
        await openCardWorkspace(cardId, options);
      } catch (error) {
        setStatus(error.message, true);
      }
    }

    function clearCardDropState() {
      state.boardDropColumnId = '';
      state.boardDropBeforeCardId = '';
      document.querySelectorAll('.column.is-drop-target').forEach((column) => column.classList.remove('is-drop-target'));
      document.querySelectorAll('.card.is-drop-before').forEach((card) => card.classList.remove('is-drop-before'));
    }

    function finishCardDrag() {
      clearCardDropState();
      if (state.boardDragCardId) {
        const dragged = document.querySelector('.card[data-card-id="' + state.boardDragCardId + '"]');
        if (dragged) dragged.classList.remove('is-dragging');
      }
      state.boardDragCardId = '';
    }

    function clearColumnDropState() {
      state.boardDropBeforeColumnId = '';
      document.querySelectorAll('.column.is-column-drop-target').forEach((column) => column.classList.remove('is-column-drop-target'));
    }

    function finishColumnDrag() {
      clearColumnDropState();
      if (state.boardDragColumnId) {
        const dragged = document.querySelector('.column[data-column-id="' + state.boardDragColumnId + '"]');
        if (dragged) dragged.classList.remove('is-column-dragging');
      }
      state.boardDragColumnId = '';
    }

    function finishBoardDrag() {
      finishCardDrag();
      finishColumnDrag();
    }

    function updateBoardDragAutoScroll(clientX, clientY) {
      if ((!state.boardDragCardId && !state.boardDragColumnId) || !els.boardScroll) return;
      const rect = els.boardScroll.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const edgeThresholdX = Math.max(48, Math.min(96, Math.round(rect.width * 0.12)));
      const edgeThresholdY = Math.max(48, Math.min(96, Math.round(rect.height * 0.12)));
      const maxStepX = Math.max(18, Math.round(edgeThresholdX * 0.34));
      const maxStepY = Math.max(18, Math.round(edgeThresholdY * 0.34));
      let deltaX = 0;
      let deltaY = 0;
      if (clientX < rect.left + edgeThresholdX) {
        deltaX = -Math.round(((rect.left + edgeThresholdX) - clientX) / edgeThresholdX * maxStepX);
      } else if (clientX > rect.right - edgeThresholdX) {
        deltaX = Math.round((clientX - (rect.right - edgeThresholdX)) / edgeThresholdX * maxStepX);
      }
      if (clientY < rect.top + edgeThresholdY) {
        deltaY = -Math.round(((rect.top + edgeThresholdY) - clientY) / edgeThresholdY * maxStepY);
      } else if (clientY > rect.bottom - edgeThresholdY) {
        deltaY = Math.round((clientY - (rect.bottom - edgeThresholdY)) / edgeThresholdY * maxStepY);
      }
      if (!deltaX && !deltaY) return;
      clampBoardScroll(els.boardScroll.scrollLeft + deltaX, els.boardScroll.scrollTop + deltaY);
    }

    function resolveDropBeforeCardId(column, clientY, draggedCardId) {
      const cards = Array.from(column.querySelectorAll('.card')).filter((card) => card.dataset.cardId !== draggedCardId);
      for (const card of cards) {
        const rect = card.getBoundingClientRect();
        if (clientY < rect.top + (rect.height / 2)) return card.dataset.cardId || '';
      }
      return '';
    }

    function resolveDropBeforeColumnId(column, clientX, draggedColumnId) {
      const dragged = String(draggedColumnId || '').trim();
      const columns = Array.from(els.board?.querySelectorAll('.column[data-column-id]') || []);
      const hoveredId = String(column?.dataset?.columnId || '').trim();
      if (!hoveredId || hoveredId === dragged) return '';
      const rect = column.getBoundingClientRect();
      const insertBeforeHovered = clientX < rect.left + (rect.width / 2);
      if (insertBeforeHovered) return hoveredId;
      const orderedColumns = columns.filter((item) => String(item.dataset.columnId || '').trim() !== dragged);
      const hoveredIndex = orderedColumns.findIndex((item) => String(item.dataset.columnId || '').trim() === hoveredId);
      if (hoveredIndex < 0 || hoveredIndex === orderedColumns.length - 1) return '';
      return String(orderedColumns[hoveredIndex + 1].dataset.columnId || '').trim();
    }

    function updateCardDropState(column, beforeCardId) {
      clearCardDropState();
      if (!column) return;
      state.boardDropColumnId = column.dataset.columnId || '';
      state.boardDropBeforeCardId = beforeCardId || '';
      column.classList.add('is-drop-target');
      if (!beforeCardId) return;
      const beforeCard = column.querySelector('.card[data-card-id="' + beforeCardId + '"]');
      if (beforeCard) beforeCard.classList.add('is-drop-before');
    }

    // @include board_moves.js

    function beginArchiveMutation(cardId, { requireActiveCard = false } = {}) {
      if (state.archiveMutationRequest) return null;
      const normalizedCardId = String(cardId || '').trim();
      if (!normalizedCardId) return null;
      const request = {};
      const viewerStateGeneration = state.viewerStateGeneration;
      const operatorSessionToken = state.operatorSessionToken;
      const cardEditingGeneration = state.cardEditingGeneration || 0;
      const cardHydrationSeq = state.cardHydrationSeq;
      state.archiveMutationRequest = request;
      const ownsRequest = () => state.archiveMutationRequest === request
        && state.viewerStateGeneration === viewerStateGeneration
        && state.operatorSessionToken === operatorSessionToken;
      const cardWorkspaceCurrent = () => ownsRequest()
        && String(state.editingId || '').trim() === normalizedCardId
        && (state.cardEditingGeneration || 0) === cardEditingGeneration
        && state.cardHydrationSeq === cardHydrationSeq;
      return {
        request,
        actorName: state.actor,
        cardId: normalizedCardId,
        ownsRequest,
        cardWorkspaceCurrent,
        isCurrent: () => requireActiveCard
          ? cardWorkspaceCurrent() && String(state.activeCard?.id || '').trim() === normalizedCardId
          : ownsRequest(),
      };
    }

    function finishArchiveMutation(context) {
      if (!context?.ownsRequest()) return false;
      state.archiveMutationRequest = null;
      syncCardArchiveAction();
      return true;
    }

    async function restoreCard(cardId) {
      const context = beginArchiveMutation(cardId);
      if (!context) return null;
      try {
        const data = await api('/api/restore_card', {
          method: 'POST',
          body: { card_id: context.cardId, actor_name: context.actorName, source: 'ui' },
        });
        if (!context.ownsRequest()) return null;
        if (data?.card && applyArchivedCardPatch(data.card)) return data.card;
        await refreshSnapshot(true);
        return context.ownsRequest() ? (data?.card || true) : null;
      } catch (error) {
        if (context.ownsRequest()) setStatus(error.message, true);
        return null;
      } finally {
        finishArchiveMutation(context);
      }
    }

    function openNewCardInColumn(columnId) {
      if (state.cardOpeningShell) closeCardModal();
      openCardModal({ column: columnId, tags: [], attachments: [], remaining_seconds: 86400 });
    }

    async function renameColumnFromButton(button) {
      if (button.hasAttribute('disabled')) {
        setStatus('КОЛОНКУ «ГОТОВЫЕ АВТОМОБИЛИ» ПЕРЕИМЕНОВАТЬ НЕЛЬЗЯ.', true);
        return;
      }
      const columnId = button.dataset.renameColumn;
      const columnLabel = button.dataset.columnLabel || columnId || 'column';
      const label = window.prompt('Новое название столбца', columnLabel);
      if (label === null) return;
      if (!label.trim()) {
        setStatus('НУЖНО УКАЗАТЬ НАЗВАНИЕ СТОЛБЦА.', true);
        return;
      }
      try {
        await api('/api/rename_column', {
          method: 'POST',
          body: { column_id: columnId, label, actor_name: state.actor, source: 'ui' },
        });
        await refreshSnapshot(true);
      } catch (error) {
        setStatus(error.message, true);
      }
    }

    async function deleteColumnFromButton(button) {
      const columnId = button.dataset.deleteColumn;
      const columnLabel = button.dataset.columnLabel || columnId || 'столбец';
      const cardsCount = finiteNonNegativeNumber(button.dataset.cardCount);
      if (button.hasAttribute('disabled')) {
        if (String(columnLabel || '').trim().toLowerCase() === READY_COLUMN_LABEL.toLowerCase()) {
          setStatus('КОЛОНКУ «ГОТОВЫЕ АВТОМОБИЛИ» УДАЛЯТЬ НЕЛЬЗЯ.', true);
          return;
        }
        if (cardsCount > 0) {
          setStatus('СНАЧАЛА УБЕРИ КАРТОЧКИ ИЗ СТОЛБЦА «' + columnLabel + '».', true);
          return;
        }
        setStatus('ПОСЛЕДНИЙ СТОЛБЕЦ УДАЛЯТЬ НЕЛЬЗЯ.', true);
        return;
      }
      if (!window.confirm('Удалить пустой столбец «' + columnLabel + '»?')) return;
      try {
        await api('/api/delete_column', { method: 'POST', body: { column_id: columnId, actor_name: state.actor, source: 'ui' } });
        await refreshSnapshot(true);
      } catch (error) {
        setStatus(error.message, true);
      }
    }

    async function handleAuxiliaryBoardClick(target, event) {
      if (target === els.stickyDockButton || target.closest('#stickyDockButton')) {
        openStickyModal();
        return true;
      }
      const stickyCloseButton = target.closest('.sticky__close');
      if (stickyCloseButton) {
        await removeSticky(stickyCloseButton.closest('.sticky').dataset.stickyId);
        return true;
      }
      if (target.closest('.sticky')) return true;
      const attachmentLink = target.closest('a[href*="/api/attachment"]');
      if (attachmentLink) {
        event.preventDefault();
        try {
          await downloadAttachment(withAccessToken(attachmentLink.getAttribute('href')));
        } catch (error) {
          setStatus(error.message, true);
        }
        return true;
      }
      if (target.dataset.restoreCard) {
        await restoreCard(target.dataset.restoreCard);
        return true;
      }
      return false;
    }

    async function handleCardWorkspaceClick(target) {
      if (target.dataset.copyVehicleField) {
        await copyVehicleFieldValue(target.dataset.copyVehicleField);
        return true;
      }
      if (target.dataset.editRepairOrderTag) {
        editRepairOrderTag(target.dataset.editRepairOrderTag);
        return true;
      }
      if (target.dataset.removeRepairOrderTag) {
        removeRepairOrderTag(target.dataset.removeRepairOrderTag);
        return true;
      }
      if (target.dataset.repairOrderTagColorChoice) {
        state.repairOrderTagColor = normalizeTagColor(target.dataset.repairOrderTagColorChoice);
        renderRepairOrderTags();
        return true;
      }
      const boardCard = target.closest('.card');
      if (boardCard) {
        // Cancel the pending hover now. Only a successful open can hide the badge.
        clearUnreadHoverTimer(boardCard.dataset.cardId);
        await openCardById(boardCard.dataset.cardId, { fromBoard: true });
        return true;
      }
      if (target.dataset.removeTag) {
        state.draftTags = state.draftTags.filter((tag) => tag.label !== target.dataset.removeTag);
        renderColorTags();
        scheduleCardSaveDirtyStateSync();
        return true;
      }
      if (target.dataset.tagColorChoice) {
        state.draftTagColor = normalizeTagColor(target.dataset.tagColorChoice);
        renderColorTags();
        scheduleCardSaveDirtyStateSync();
        return true;
      }
      if (target.dataset.suggestTag) {
        addSuggestedTag({ label: target.dataset.suggestTag, color: target.dataset.suggestColor });
        return true;
      }
      const previewFileTarget = target.closest('[data-preview-file]');
      if (previewFileTarget && state.editingId) {
        await previewActiveCardAttachment(previewFileTarget.dataset.previewFile);
        return true;
      }
      if (target.dataset.closeFilePreview) {
        clearFilePreview();
        return true;
      }
      if (target.dataset.removeFile && state.editingId) {
        await removeActiveCardAttachment(target.dataset.removeFile);
        return true;
      }
      return false;
    }

    function openBoardSettings() {
      applyBoardScale(normalizeBoardScale(state.boardScale), { syncInput: true });
      syncExtraBoardColumnSettingsForm();
      pushModal('settings', els.boardSettingsModal);
    }

    function openDisplayDashboard() {
      const popup = window.open('/dashboard', 'autostop-display-dashboard');
      if (!popup) {
        setStatus('БРАУЗЕР ЗАБЛОКИРОВАЛ ОКНО ДАШБОРДА.', true);
        return;
      }
      popup.focus();
    }

    function openModuleMap() {
      const popup = window.open('/module-map', 'autostop-module-map');
      if (!popup) {
        setStatus('БРАУЗЕР ЗАБЛОКИРОВАЛ ОКНО ИНФРАСТРУКТУРЫ МЕНЕДЖЕРА.', true);
        return;
      }
      popup.focus();
    }

    function openManagerStructure() {
      const popup = window.open('/manager-structure', 'autostop-manager-structure');
      if (!popup) {
        setStatus('БРАУЗЕР ЗАБЛОКИРОВАЛ ОКНО КОНСТРУКТОРА СТРУКТУРЫ МЕНЕДЖЕРА.', true);
        return;
      }
      popup.focus();
    }

    // @include display_dashboard_workspace.js
    function handleBoardScaleInput() {
      zoomBoardTo(Number(els.boardScaleInput.value) / 100);
    }

    async function resetBoardScaleToDefault() {
      els.boardScaleInput.value = '100';
      zoomBoardTo(1, { syncInput: true });
      await saveBoardScale();
    }

    async function createColumnFromBoard() {
      const label = window.prompt('Название столбца');
      if (!label) return;
      try {
        await api('/api/create_column', { method: 'POST', body: { label, actor_name: state.actor, source: 'ui' } });
        await refreshSnapshot(true);
      } catch (error) {
        setStatus(error.message, true);
      }
    }

    function openRepairOrdersModal() {
      if (repairOrdersModalIsOpen()) return;
      state.repairOrdersFilter = 'open';
      state.repairOrdersQuery = '';
      state.repairOrdersRemoteQuery = '';
      state.repairOrdersSearchField = 'summary';
      state.repairOrdersSortBy = 'number';
      state.repairOrdersSortDir = 'desc';
      if (state.repairOrdersLoadTimer) {
        window.clearTimeout(state.repairOrdersLoadTimer);
        state.repairOrdersLoadTimer = null;
      }
      state.repairOrdersItems = [];
      state.repairOrdersMetaState = null;
      setRepairOrdersSearchLoading(true);
      updateRepairOrdersTabs();
      renderRepairOrdersView();
      maybeOpenModal(els.repairOrdersModal, true);
      loadRepairOrders(false);
    }

    // @include inventory_edit_state.js
    // @include inventory_material_state.js
    // @include inventory_workspace.js

    const cashboxRubles = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 });

    function cashboxFormatMinorAmount(value) {
      const amount = finiteNumber(value);
      const rounded = Math.round(Math.abs(amount) / 100);
      const sign = amount < 0 && rounded > 0 ? '-' : '';
      return sign + cashboxRubles.format(rounded) + ' ₽';
    }

    function filteredCashboxTransactions() {
      return Array.isArray(state.activeCashbox?.transactions) ? state.activeCashbox.transactions : [];
    }

    function visibleCashboxTransactions() {
      const rows = filteredCashboxTransactions();
      return state.mobileLite && !state.activeCashbox?.mobileExpanded ? rows.slice(0, MOBILE_CASHBOX_TRANSACTION_LIMIT) : rows;
    }

    function cashboxCancelledTransactionIds() {
      const ids = new Set();
      filteredCashboxTransactions().forEach((item) => {
        const kind = String(item?.transaction_kind || '').trim();
        const relatedId = String(item?.related_transaction_id || '').trim();
        if (kind === 'cashbox_cancellation' && relatedId) ids.add(relatedId);
      });
      return ids;
    }

    function cashboxTransactionCanBeCancelled(item) {
      return cashboxCancellationAllowed(item, cashboxCancelledTransactionIds());
    }

    function cashboxCancellationAllowed(item, cancelled) {
      const transactionId = String(item?.id || '').trim();
      if (!transactionId || item.transfer_review_required) return false;
      const kind = String(item?.transaction_kind || '').trim().toLowerCase();
      if (kind === 'cashbox_cancellation' || kind === 'cashbox_cancelled') return false;
      return !cancelled.has(transactionId);
    }

    function cashboxTransactionById(transactionId) {
      const normalizedId = String(transactionId || '').trim();
      if (!normalizedId) return null;
      return filteredCashboxTransactions().find((item) => String(item?.id || '') === normalizedId) || null;
    }

    function cashboxTransactionSourceLabel(item) {
      const payloadLabel = String(item?.source_label ?? item?.sourceLabel ?? '').trim();
      if (payloadLabel) return payloadLabel;
      const transactionKind = String(item?.transaction_kind ?? item?.transactionKind ?? '').trim().toLowerCase();
      if (transactionKind === 'repair_order_payment') return 'заказ-наряд';
      if (transactionKind === 'salary_payout') return 'зарплата';
      if (transactionKind === 'salary_advance') return 'аванс';
      const note = String(item?.note || '').trim();
      if (note.toLowerCase().startsWith('перемещение')) return 'перемещение';
      if (/заказ-наряд\s*№/i.test(note)) return 'заказ-наряд';
      const source = String(item?.source || '').trim().toLowerCase();
      if (source === 'ui') return 'ручное';
      if (source === 'mcp') return 'mcp';
      return source ? source : 'система';
    }

    function resetCashboxDragState() {
      state.cashboxDragId = '';
      state.cashboxDropBeforeId = '';
      syncCashboxDragClasses();
    }

    function syncCashboxDragClasses() {
      if (!els.cashboxesList) return;
      const isDragActive = Boolean(state.cashboxDragId);
      const isDropEnd = state.cashboxDropBeforeId === '__end__';
      els.cashboxesList.classList.toggle('is-drag-active', isDragActive);
      els.cashboxesList.classList.toggle('is-drop-end', isDropEnd);
      els.cashboxesList.querySelectorAll('[data-cashbox-id]').forEach((row) => {
        const cashboxId = String(row.dataset.cashboxId || '').trim();
        row.classList.toggle('is-dragging', Boolean(cashboxId && cashboxId === state.cashboxDragId));
        row.classList.toggle('is-drop-target', Boolean(cashboxId && cashboxId === state.cashboxDropBeforeId && cashboxId !== state.cashboxDragId));
      });
    }

    function setCashboxDropBeforeId(nextId) {
      const normalized = String(nextId || '').trim();
      if (state.cashboxDropBeforeId === normalized) return false;
      state.cashboxDropBeforeId = normalized;
      syncCashboxDragClasses();
      return true;
    }

    function cashboxBalanceMinor(cashbox) {
      return finiteNumber(cashbox?.statistics?.balance_minor);
    }

    function cashboxBalanceDisplay(cashbox) {
      const statistics = cashbox?.statistics;
      if (
        !statistics
        || (statistics.balance_display == null && statistics.balance_minor == null)
      ) return '';
      const balanceMinor = cashboxBalanceMinor(cashbox);
      return String(statistics.balance_display || cashboxFormatMinorAmount(balanceMinor));
    }

    function cashboxBalanceSign(balanceMinor) {
      return finiteNumber(balanceMinor) < 0 ? 'negative' : 'positive';
    }

    function invalidateCashboxesCache() {
      state.cashboxOptionsRequest = null;
      state.cashboxesLoaded = false;
      state.cashboxesReferencesOnly = false;
      state.cashboxJournalData = null;
    }

    function cashboxesModalIsOpen() {
      return Boolean(els.cashboxesModal?.classList.contains('is-open'));
    }

    function cashboxWorkspaceIsOpen() {
      return cashboxesModalIsOpen() || (state.mobileLite && state.mobileView === 'cashboxes');
    }

    function cashboxDetailIsExposed() {
      const top = state.modalStack?.at(-1)?.key;
      return !document.hidden && cashboxWorkspaceIsOpen() && (!top || top === 'cashboxes')
        && (!state.mobileLite || state.mobileView === 'cashboxes')
        && !state.cashboxMoneyRequest && !state.cashboxCancelTransactionId
        && !(state.mobileLite && state.mobileCashboxAction);
    }

    function cashboxMutationPath(path) {
      const normalizedPath = String(path || '').split('?')[0];
      return [
        '/api/create_cash_transaction',
        '/api/create_cashbox_transfer',
        '/api/cancel_cash_transaction',
        '/api/cancel_last_cash_transaction',
        '/api/create_employee_salary_transaction',
        '/api/update_card',
        '/api/update_repair_order',
        '/api/set_repair_order_status',
      ].includes(normalizedPath);
    }

    function notifyCashboxesMutation(path, method = 'GET') {
      if (String(method || 'GET').toUpperCase() === 'GET') return;
      if (!cashboxMutationPath(path)) return;
      invalidateCashboxesCache();
    }

    async function refreshCashboxesAfterMoneyMutation({ openModal = false, deferDetail = true } = {}) {
      invalidateCashboxesCache();
      const shouldReload = openModal
        || cashboxesModalIsOpen()
        || (state.mobileLite && state.mobileView === 'cashboxes');
      if (!shouldReload) return;
      return await loadCashboxes(openModal, { deferDetail });
    }

    function cashboxDropBeforeIdFromRow(row, clientY) {
      const targetId = String(row?.dataset?.cashboxId || '').trim();
      if (!targetId || targetId === state.cashboxDragId) return '';
      const items = Array.isArray(state.cashboxes) ? state.cashboxes : [];
      const index = items.findIndex((item) => item.id === targetId);
      if (index < 0) return '__end__';
      const rect = row.getBoundingClientRect();
      const before = finiteNumber(clientY) < (rect.top + rect.height / 2);
      if (before) return targetId;
      return items[index + 1]?.id || '__end__';
    }

    function normalizeCashboxNotificationTone(value) {
      const tone = String(value || '').trim().toLowerCase();
      return ['income', 'transfer', 'expense'].includes(tone) ? tone : '';
    }

    function cashboxTransactionNotificationAttributes(transactionId) {
      const tone = normalizeCashboxNotificationTone(state.cashboxNotificationHighlights.get(transactionId));
      return tone
        ? ' data-cashbox-notification-tone="' + escapeHtml(tone) + '" data-cashbox-notification-transaction-id="' + escapeHtml(transactionId) + '"'
        : '';
    }

    function renderCashboxNotificationIndicator() {
      const notification = state.cashboxNotification || {};
      const tone = notification?.has_unread
        ? normalizeCashboxNotificationTone(notification?.tone)
        : '';
      if (tone) els.cashboxesButton.dataset.cashboxNotificationTone = tone;
      else delete els.cashboxesButton.dataset.cashboxNotificationTone;
      const unreadCount = finiteNonNegativeNumber(notification?.unread_count);
      const label = tone && unreadCount
        ? ('КАССЫ · НОВЫХ СОБЫТИЙ: ' + unreadCount)
        : 'КАССЫ';
      els.cashboxesButton.setAttribute('aria-label', label);
      if (tone && unreadCount) els.cashboxesButton.title = label;
      else els.cashboxesButton.removeAttribute('title');
    }

    function clearCashboxNotificationHighlights() {
      state.cashboxNotificationHighlightTimers.forEach((timerId) => window.clearTimeout(timerId));
      state.cashboxNotificationHighlightTimers.clear();
      state.cashboxNotificationHighlights.clear();
      document.querySelectorAll('[data-cashbox-notification-transaction-id]').forEach((row) => {
        cashboxRowMarkup.delete(row);
        row.removeAttribute('data-cashbox-notification-tone');
        row.removeAttribute('data-cashbox-notification-transaction-id');
      });
    }

    function captureCashboxNotificationHighlights(notification) {
      clearCashboxNotificationHighlights();
      const items = Array.isArray(notification?.unread_transactions)
        ? notification.unread_transactions
        : [];
      items.forEach((item) => {
        const transactionId = String(item?.transaction_id || '').trim();
        const tone = normalizeCashboxNotificationTone(item?.tone);
        if (transactionId && tone) state.cashboxNotificationHighlights.set(transactionId, tone);
      });
    }

    function scheduleCashboxNotificationHighlightTimers() {
      document.querySelectorAll('[data-cashbox-notification-transaction-id]').forEach((row) => {
        const transactionId = String(row.getAttribute('data-cashbox-notification-transaction-id') || '').trim();
        if (!transactionId || state.cashboxNotificationHighlightTimers.has(transactionId)) return;
        const timerId = window.setTimeout(() => {
          state.cashboxNotificationHighlightTimers.delete(transactionId);
          state.cashboxNotificationHighlights.delete(transactionId);
          document.querySelectorAll('[data-cashbox-notification-transaction-id="' + CSS.escape(transactionId) + '"]').forEach((currentRow) => {
            cashboxRowMarkup.delete(currentRow);
            currentRow.removeAttribute('data-cashbox-notification-tone');
            currentRow.removeAttribute('data-cashbox-notification-transaction-id');
          });
        }, 3000);
        state.cashboxNotificationHighlightTimers.set(transactionId, timerId);
      });
    }

    function applyCashboxNotification(notification) {
      state.cashboxNotificationRevision += 1;
      state.cashboxNotification = notification && typeof notification === 'object'
        ? notification
        : null;
      renderCashboxNotificationIndicator();
    }

    function cashboxNotificationViewerGuard() {
      const generation = state.viewerStateGeneration;
      const session = state.operatorSessionToken;
      const accessRevision = state.employeesCashboxesAccessRevision;
      return () => state.viewerStateGeneration === generation
        && state.operatorSessionToken === session
        && state.employeesCashboxesAccessRevision === accessRevision;
    }

    function acknowledgeCashboxNotifications(notification, options = {}) {
      const { isCurrent = () => true, applyResult = () => true, onSend = () => {}, initializeOnly = false, cashboxId = '' } = options;
      const isViewerCurrent = cashboxNotificationViewerGuard();
      const actor = state.actor;
      const throughTransactionId = String(notification?.through_transaction_id || '').trim();
      const previous = state.cashboxNotificationSeenPromise;
      const canSend = () => isViewerCurrent() && isCurrent() && operatorCanAccessEmployeesCashboxes();
      const request = (async () => {
        if (previous) await previous.catch(() => {});
        if (!canSend()) return null;
        // Earlier queued receipts may have updated the indicator before this write starts.
        const revision = state.cashboxNotificationRevision;
        onSend();
        const controller = new AbortController();
        const timeout = window.setTimeout(() => controller.abort(), CASHBOX_NOTIFICATION_ACK_TIMEOUT_MS);
        try {
          const data = await api('/api/mark_cashbox_notifications_seen', {
            method: 'POST',
            signal: controller.signal,
            body: {
              through_transaction_id: throughTransactionId,
              exact_boundary: true,
              ...(cashboxId ? { cashbox_id: cashboxId } : {}),
              ...(initializeOnly ? { initialize_only: true } : {}),
              actor_name: actor,
              source: 'ui',
            },
          });
          if (isViewerCurrent() && applyResult() && revision === state.cashboxNotificationRevision) {
            applyCashboxNotification(data?.notification || null);
          }
          return data;
        } finally {
          window.clearTimeout(timeout);
        }
      })().finally(() => {
        if (state.cashboxNotificationSeenPromise === request) {
          state.cashboxNotificationSeenPromise = null;
        }
      });
      state.cashboxNotificationSeenPromise = request;
      return request;
    }

    function paintedCashboxBoundary(notification, cashboxId) {
      const scope = notification?.by_cashbox?.[cashboxId];
      if (!scope?.needs_ack || state.activeCashboxId !== cashboxId) return '';
      const shown = new Set(visibleCashboxTransactions().map((row) => row.id));
      const latest = scope.through_transaction_id;
      // A new operator starts at the opening boundary of this cashbox only.
      if (notification.initialized === false && shown.has(latest)) return latest;
      const unread = scope.unread_transaction_ids || [];
      let through = '';
      for (const id of unread) {
        if (!shown.has(id)) return through;
        through = id;
      }
      // The server bounds this oldest-first prefix. Never jump over unseen rows.
      if (unread.length === scope.unread_count && shown.has(latest)) return latest;
      return through;
    }

    function scheduleCashboxNotificationAcknowledgement(loadContext, cashboxId) {
      const pending = state.cashboxNotificationForOpen;
      if (!pending || pending.cashboxId !== cashboxId || pending.scheduledLoad === loadContext) return;
      pending.scheduledLoad = loadContext;
      const sameOpen = () => isCurrentCashboxesLoadIntent(loadContext)
        && cashboxDetailIsExposed() && state.activeCashboxId === cashboxId;
      const isCurrent = () => state.cashboxNotificationForOpen === pending
        && pending.scheduledLoad === loadContext && sameOpen();
      const release = () => {
        if (pending.scheduledLoad === loadContext) pending.scheduledLoad = null;
      };
      const viewerIsCurrent = cashboxNotificationViewerGuard();
      const readBack = async () => {
        await state.cashboxNotificationRefreshPromise;
        return viewerIsCurrent() ? refreshCashboxNotification({ initialize: false, refreshOpen: false }) : null;
      };
      window.requestAnimationFrame(() => window.requestAnimationFrame(async () => {
        let through;
        try {
          if (!isCurrent()) return;
          through = paintedCashboxBoundary(pending.notification, cashboxId);
          if (!through) return;
          const data = await acknowledgeCashboxNotifications({ through_transaction_id: through }, {
            cashboxId,
            isCurrent: () => isCurrent() && paintedCashboxBoundary(pending.notification, cashboxId) === through,
            onSend: () => { state.cashboxNotificationForOpen = null; },
          });
          const previous = pending.notification.by_cashbox[cashboxId];
          const next = data?.notification;
          // Continue a truncated prefix only after a confirmed advance at the same opening boundary.
          if (data?.meta?.changed && sameOpen() && next === state.cashboxNotification
            && previous.unread_count > previous.unread_transaction_ids.length
            && through === previous.unread_transaction_ids.at(-1)
            && previous.through_transaction_id === next?.by_cashbox?.[cashboxId]?.through_transaction_id) {
            state.cashboxNotificationForOpen = { cashboxId, notification: next };
            scheduleCashboxNotificationAcknowledgement(loadContext, cashboxId);
          }
        } catch (error) {
          const current = await readBack();
          const scope = current?.by_cashbox?.[cashboxId];
          if (error.status !== 409 || error.code !== 'state_write_conflict' || !through || !scope?.needs_ack
            || scope.through_transaction_id !== pending.notification.by_cashbox[cashboxId].through_transaction_id) return;
          const canRetry = () => sameOpen() && state.cashboxNotification === current
            && paintedCashboxBoundary(current, cashboxId) === through;
          try {
            await acknowledgeCashboxNotifications({ through_transaction_id: through }, {
              cashboxId, isCurrent: canRetry, applyResult: canRetry,
            });
          } catch (_) {
            await readBack();
          }
        } finally {
          release();
        }
      }));
    }

    async function refreshCashboxNotification({ initialize = true, refreshOpen = true } = {}) {
      if (!state.actor || !state.operatorSessionToken) return null;
      if (!operatorCanAccessEmployeesCashboxes()) {
        if (state.cashboxNotification) applyCashboxNotification(null);
        return null;
      }
      const foregroundCashboxBusy = () => state.cashboxesLoadController
        || state.cashboxNotificationSeenPromise || state.cashboxNotificationForOpen?.scheduledLoad;
      if (document.hidden || foregroundCashboxBusy()) return null;
      if (state.cashboxNotificationRefreshPromise) return state.cashboxNotificationRefreshPromise;
      const viewer = captureViewerRequestContext();
      const accessRevision = state.employeesCashboxesAccessRevision;
      const notificationRevision = state.cashboxNotificationRevision;
      const cashboxesRequestSeq = state.cashboxesRequestSeq;
      const watchId = state.activeCashboxId && cashboxDetailIsExposed() ? state.activeCashboxId : '';
      const isCurrent = () => viewer.isCurrent()
        && accessRevision === state.employeesCashboxesAccessRevision
        && cashboxesRequestSeq === state.cashboxesRequestSeq
        && operatorCanAccessEmployeesCashboxes() && !document.hidden;
      const canInitialize = () => isCurrent() && !state.cashboxesLoadController
        && !cashboxWorkspaceIsOpen();
      let request = null;
      request = (async () => {
        try {
          const path = '/api/list_cashboxes?limit=1' + (watchId ? '&cashbox_id=' + encodeURIComponent(watchId) : '');
          const data = await api(path, { retryRead: false });
          if (!isCurrent() || foregroundCashboxBusy()
            || notificationRevision !== state.cashboxNotificationRevision) return null;
          const notification = data?.notification || null;
          if (notification || data?.meta?.notification_unavailable !== true) applyCashboxNotification(notification);
          const updatedAt = data?.meta?.active_cashbox_updated_at;
          if (refreshOpen && watchId && state.activeCashbox?.cashbox?.id === watchId && cashboxDetailIsExposed()) {
            if (updatedAt === null) {
              await loadCashboxes(false, { deferDetail: true });
            } else if (updatedAt && (updatedAt !== state.activeCashbox.cashbox.updated_at || !state.activeCashbox.meta?.transaction_limit)) {
              await loadCashboxDetail(watchId, { background: true, notification });
            } else if (notification?.by_cashbox?.[watchId]?.needs_ack && paintedCashboxBoundary(notification, watchId)) {
              // A regular poll can recover a lost write or a paint covered by a dialog.
              prepareCashboxAcknowledgement(watchId, notification);
              scheduleCashboxNotificationAcknowledgement({ seq: cashboxesRequestSeq, isViewerCurrent: viewer.isCurrent }, watchId);
            }
          }
          if (initialize && notification?.initialized === false && notification.needs_ack !== false
            && !state.cashboxNotificationSeenPromise && canInitialize()) {
            void acknowledgeCashboxNotifications(notification, {
              isCurrent: canInitialize, applyResult: canInitialize, initializeOnly: true,
            }).catch(() => {});
          }
          return notification;
        } catch (_) {
          return null;
        } finally {
          if (state.cashboxNotificationRefreshPromise === request) {
            state.cashboxNotificationRefreshPromise = null;
          }
        }
      })();
      state.cashboxNotificationRefreshPromise = request;
      return request;
    }

    function prepareCashboxAcknowledgement(cashboxId, notification) {
      state.cashboxNotificationForOpen = notification?.by_cashbox?.[cashboxId]?.needs_ack
        ? { cashboxId, notification } : null;
      if (notification?.has_unread) captureCashboxNotificationHighlights(notification);
    }

    function syncCashboxInList(cashbox) {
      if (!cashbox?.id) return;
      const nextItems = (state.cashboxes || []).slice();
      const index = nextItems.findIndex((item) => item.id === cashbox.id);
      if (index >= 0) nextItems[index] = cashbox;
      else nextItems.push(cashbox);
      nextItems.sort((left, right) => {
        const orderDiff = finiteNumber(left?.order) - finiteNumber(right?.order);
        if (orderDiff) return orderDiff;
        const nameDiff = String(left?.name || '').localeCompare(String(right?.name || ''), 'ru', { sensitivity: 'base' });
        if (nameDiff) return nameDiff;
        return String(left?.id || '').localeCompare(String(right?.id || ''));
      });
      state.cashboxes = nextItems;
    }

    function renderCashboxesList() {
      const items = Array.isArray(state.cashboxes) ? state.cashboxes : [];
      const isDropEnd = state.cashboxDropBeforeId === '__end__';
      els.cashboxesList.classList.toggle('is-drop-end', isDropEnd);
      els.cashboxesList.innerHTML = items.length ? items.map((item) => {
        const stats = item?.statistics || {};
        const balanceMinor = cashboxBalanceMinor(item);
        const balanceDisplay = cashboxBalanceDisplay(item);
        const balanceSign = String(stats?.balance_sign || cashboxBalanceSign(balanceMinor));
        const activeClass = item.id === state.activeCashboxId ? ' is-active' : '';
        const draggingClass = item.id === state.cashboxDragId ? ' is-dragging' : '';
        const dropClass = item.id === state.cashboxDropBeforeId ? ' is-drop-target' : '';
        return '<div class="cashbox-row' + activeClass + draggingClass + dropClass + '" role="button" tabindex="0" data-cashbox-id="' + escapeHtml(item.id) + '" draggable="true" title="Перетащите, чтобы изменить порядок касс">'
          + '<div class="cashbox-row__head">'
          + '<div class="cashbox-row__name">' + escapeHtml(item.name || '—') + '</div>'
          + '<div class="cashbox-row__balance" data-balance-sign="' + escapeHtml(balanceSign) + '">' + escapeHtml(balanceDisplay) + '</div>'
          + '</div>'
          + '</div>';
      }).join('') : '<div class="cashboxes-empty">КАСС ПОКА НЕТ.</div>';
      syncCashboxDragClasses();
      renderMobileShell({ skipRepairOrderList: true });
    }

    const cashboxRowMarkup = new WeakMap();

    function updateCashboxRows(rows, moreHtml) {
      const list = els.cashboxTransactions;
      if (!rows.length) {
        list.innerHTML = '<div class="cashboxes-empty">ПО ФИЛЬТРУ НИЧЕГО НЕ НАЙДЕНО.</div>';
        return;
      }
      // Reuse unchanged rows across appends, refreshes and insertion at the head.
      // Match complete markup so cancellation state and changed order links render too.
      const available = new Map();
      for (const row of list.children) {
        const markup = cashboxRowMarkup.get(row);
        if (markup) available.set(markup, row);
      }
      let anchor = list.firstElementChild;
      let pending = [];
      function flush() {
        if (!pending.length) return;
        const html = pending.join('');
        if (anchor) anchor.insertAdjacentHTML('beforebegin', html);
        else list.insertAdjacentHTML('beforeend', html);
        let node = anchor ? anchor.previousElementSibling : list.lastElementChild;
        for (let i = pending.length - 1; i >= 0; i--, node = node.previousElementSibling) {
          cashboxRowMarkup.set(node, pending[i]);
        }
        pending = [];
      }
      for (const markup of rows) {
        const row = available.get(markup);
        if (!row) {
          pending.push(markup);
          continue;
        }
        available.delete(markup);
        flush();
        if (row !== anchor) list.insertBefore(row, anchor);
        anchor = row.nextElementSibling;
      }
      flush();
      while (anchor) {
        const next = anchor.nextElementSibling;
        anchor.remove();
        anchor = next;
      }
      if (moreHtml) list.insertAdjacentHTML('beforeend', moreHtml);
    }

    function renderCashboxTransactions() {
      const transactions = filteredCashboxTransactions();
      const meta = state.activeCashbox?.meta || {};
      const cancelled = cashboxCancelledTransactionIds();
      const rows = transactions.map((item) => {
        const transactionId = String(item?.id || '').trim();
        const notificationAttributes = cashboxTransactionNotificationAttributes(transactionId);
        const direction = item?.direction === 'expense' ? 'expense' : 'income';
        const note = String(item?.note || '').trim() || 'Без комментария';
        const actor = String(item?.actor_name || '').trim() || '—';
        const sourceLabel = cashboxTransactionSourceLabel(item);
        const linkParts = [];
        if (item?.repair_order_number) linkParts.push('ЗН №' + String(item.repair_order_number));
        if (item?.repair_order_vehicle) linkParts.push(String(item.repair_order_vehicle));
        const flags = cashJournalLinkFlags(item);
        if (item.transfer_review_required) flags.push('Нужна сверка');
        const contextLabel = 'Источник: ' + sourceLabel + (linkParts.length ? ' · ' + linkParts.join(' · ') : '');
        const contextHtml = escapeHtml(contextLabel) + (flags.length ? '<div class="cashbox-journal-link-flags">' + flags.map((flag) => '<span class="cashbox-journal-link-flag">' + escapeHtml(flag) + '</span>').join('') + '</div>' : '');
        const absoluteAmount = cashboxFormatMinorAmount(item?.amount_minor ?? 0).replace(/^-/, '');
        const canCancel = cashboxCancellationAllowed(item, cancelled);
        const cancelLabel = item.transfer_peer ? 'Отменить перемещение' : 'Отменить платеж';
        const cancelHtml = canCancel
          ? '<button class="cashbox-transaction__cancel" type="button" data-cashbox-transaction-cancel="' + escapeHtml(item.id || '') + '" title="' + cancelLabel + '" aria-label="' + cancelLabel + '">&times;</button>'
          : '<button class="cashbox-transaction__cancel" type="button" hidden aria-hidden="true" tabindex="-1">&times;</button>';
        return '<div class="cashbox-transaction" data-cashbox-transaction-id="' + escapeHtml(transactionId) + '"' + notificationAttributes + '>'
          + '<div class="cashbox-transaction__badge" data-direction="' + escapeHtml(direction) + '">' + escapeHtml(direction === 'expense' ? 'списание' : 'поступление') + '</div>'
          + '<div class="cashbox-transaction__body"><div class="cashbox-transaction__summary"><div class="cashbox-transaction__note">' + escapeHtml(note) + '</div><div class="cashbox-transaction__context">' + contextHtml + '</div></div><div class="cashbox-transaction__meta">' + escapeHtml(item?.business_datetime_display || formatDate(item?.created_at)) + ' | ' + escapeHtml(actor) + '</div></div>'
          + '<div class="cashbox-transaction__amount" data-direction="' + escapeHtml(direction) + '">' + escapeHtml(direction === 'expense' ? '-' : '+') + escapeHtml(absoluteAmount) + '</div>'
          + cancelHtml
          + '</div>';
      });
      const hasMore = Boolean(meta?.has_more);
      const total = finiteNonNegativeNumber(meta?.transactions_total, transactions.length);
      const moreHtml = hasMore
        ? '<button class="btn btn--ghost cashbox-transactions__more" type="button" data-cashbox-transactions-load-more="true">ПОКАЗАТЬ ЕЩЁ · ' + escapeHtml(String(transactions.length)) + '/' + escapeHtml(String(total)) + '</button>'
        : '';
      updateCashboxRows(rows, moreHtml);
      scheduleCashboxNotificationHighlightTimers();
    }

    function renderCashboxDetail() {
      const cashbox = state.activeCashbox?.cashbox || null;
      if (!cashbox) {
        els.cashboxDetailTitle.textContent = 'КАССА НЕ ВЫБРАНА';
        els.cashboxDetailMeta.textContent = '';
        els.cashboxIncomeButton.disabled = true;
        els.cashboxTransferButton.disabled = true;
        els.cashboxExpenseButton.disabled = true;
        els.cashboxTransactions.innerHTML = '<div class="cashboxes-empty">НЕТ ДАННЫХ.</div>';
        closeCashboxCancelPopover();
        renderMobileShell({ skipRepairOrderList: true });
        return;
      }
      els.cashboxDetailTitle.textContent = cashbox.name || 'КАССА';
      els.cashboxDetailMeta.textContent = '';
      els.cashboxIncomeButton.disabled = false;
      els.cashboxTransferButton.disabled = (Array.isArray(state.cashboxes) ? state.cashboxes.length : 0) < 2;
      els.cashboxExpenseButton.disabled = false;
      renderCashboxTransactions();
      if (state.cashboxCancelTransactionId && !cashboxTransactionById(state.cashboxCancelTransactionId)) {
        closeCashboxCancelPopover();
      }
      renderMobileShell({ skipRepairOrderList: true });
      state.cashboxMoneyRequest?.lock();
    }

    function abortCashboxesLoad() {
      if (state.cashboxesLoadController) {
        state.cashboxesLoadController.abort();
      }
      state.cashboxesLoadController = null;
      state.cashboxesRequestSeq += 1;
      state.cashboxNotificationForOpen = null;
    }

    function beginCashboxesLoad() {
      if (state.cashboxesLoadController) {
        state.cashboxesLoadController.abort();
      }
      const controller = new AbortController();
      state.cashboxesLoadController = controller;
      state.cashboxesRequestSeq += 1;
      return {
        controller, seq: state.cashboxesRequestSeq,
        isViewerCurrent: cashboxNotificationViewerGuard(),
        notificationRevision: state.cashboxNotificationRevision,
      };
    }

    function isCurrentCashboxesLoadIntent(loadContext) {
      return loadContext.isViewerCurrent() && state.cashboxesRequestSeq === loadContext.seq;
    }

    function isCurrentCashboxesLoad(loadContext) {
      return Boolean(
        loadContext
        && state.cashboxesLoadController === loadContext.controller
        && isCurrentCashboxesLoadIntent(loadContext)
        && (state.mobileLite || els.cashboxesModal?.classList.contains('is-open'))
      );
    }

    function finishCashboxesLoad(loadContext) {
      if (state.cashboxesLoadController === loadContext?.controller) {
        state.cashboxesLoadController = null;
      }
    }

    function showCashboxPage(data, normalizedId, transactionOffset = 0) {
      const nextTransactions = Array.isArray(data?.transactions) ? data.transactions : [];
      const transactions = transactionOffset ? visibleCashboxTransactions().concat(nextTransactions) : nextTransactions;
      state.activeCashboxId = data?.cashbox?.id || normalizedId;
      state.activeCashbox = {
        cashbox: data?.cashbox || null,
        transactions,
        mobileExpanded: state.mobileLite && transactionOffset > 0,
        meta: data?.meta || {},
        statistics: data?.cashbox?.statistics || {},
      };
      if (data?.cashbox) syncCashboxInList(data.cashbox);
      renderCashboxesList();
      renderCashboxDetail();
    }

    function currentCashboxSummary(box, summary) {
      return box?.id && box.id === summary?.id && box.updated_at === summary.updated_at
        && Boolean(box.updated_at) && Number.isSafeInteger(box.statistics?.balance_minor)
        && box.statistics.balance_minor === summary.statistics?.balance_minor;
    }

    function distinctCashboxes(boxes) {
      return Array.isArray(boxes) && boxes.every(box => box?.id)
        && new Set(boxes.map(box => box.id)).size === boxes.length;
    }

    function cashboxViewHasPage(view, cashboxId) {
      const detail = view?.detail;
      const page = detail?.transactions;
      const meta = detail?.meta;
      return distinctCashboxes(view?.cashboxes) && Array.isArray(page)
        && view.cashboxes.every(box => box?.id && box.updated_at && Number.isSafeInteger(box.statistics?.balance_minor))
        && currentCashboxSummary(detail?.cashbox, view.cashboxes.find(box => box?.id === cashboxId))
        && meta?.transaction_offset === 0 && meta.transaction_limit === CASHBOX_TRANSACTION_PAGE_SIZE
        && Number.isSafeInteger(meta.transactions_total)
        && meta.has_more === (meta.transactions_total > page.length)
        && meta.transactions_total === detail.cashbox.statistics.transactions_total
        && page.length === Math.min(meta.transactions_total, CASHBOX_TRANSACTION_PAGE_SIZE)
        && page.every(row => row?.id && row.cashbox_id === cashboxId)
        && new Set(page.map(row => row.id)).size === page.length;
    }

    function cashboxLoading() {
      // Keep the selection hint for a retry, never a writable previous detail.
      state.activeCashbox = null;
      if (state.cashboxCancelTransactionId) closeCashboxCancelPopover();
      els.cashboxIncomeButton.disabled = true;
      els.cashboxExpenseButton.disabled = true;
      els.cashboxTransferButton.disabled = true;
      els.cashboxDetailTitle.textContent = 'ЗАГРУЖАЮ КАССЫ...';
      els.cashboxDetailMeta.textContent = '';
      els.cashboxTransactions.innerHTML = '<div class="cashboxes-empty">ЗАГРУЖАЮ ДВИЖЕНИЯ...</div>';
    }

    async function loadCashboxDetail(cashboxId, { openModal = false, offset = 0, append = false, loadContext = null, notification, background = false } = {}) {
      const normalizedId = String(cashboxId || '').trim();
      if (!normalizedId) return null;
      if (openModal) maybeOpenModal(els.cashboxesModal, true);
      const ownsLoadContext = !loadContext;
      const previous = state.activeCashbox;
      const previousRevision = previous?.cashbox?.updated_at;
      if (!loadContext) {
        loadContext = beginCashboxesLoad();
        if (!state.mobileLite && !background && !append) cashboxLoading();
        if (notification === undefined && (append || state.activeCashboxId !== normalizedId)) notification = state.cashboxNotification;
        prepareCashboxAcknowledgement(normalizedId, notification);
      }
      const previouslyShown = append && paintedCashboxBoundary(notification, normalizedId);
      const current = () => isCurrentCashboxesLoad(loadContext) && cashboxWorkspaceIsOpen()
        && (!background || (cashboxDetailIsExposed() && state.activeCashboxId === normalizedId));
      try {
        if (!current()) return null;
        const readPage = (transactionOffset) => api('/api/get_cashbox?cashbox_id=' + encodeURIComponent(normalizedId) + '&transaction_limit=' + CASHBOX_TRANSACTION_PAGE_SIZE + '&transaction_offset=' + transactionOffset + '&compact=true', {
          retryRead: false, readController: loadContext.controller,
        });
        let transactionOffset = finiteNonNegativeNumber(offset);
        let data = await readPage(transactionOffset);
        if (!current()) return null;
        if (append && (!previousRevision || previousRevision !== data?.cashbox?.updated_at
          || previous?.cashbox?.id !== normalizedId || previous !== state.activeCashbox
          || transactionOffset !== visibleCashboxTransactions().length)) {
          // The offset belongs to the old ordering. Restart once at the new head.
          transactionOffset = 0;
          data = await readPage(0);
          if (!current()) return null;
        }
        if (data?.cashbox?.id !== normalizedId) throw new Error('НЕ УДАЛОСЬ ПОДТВЕРДИТЬ ВЫБРАННУЮ КАССУ.');
        showCashboxPage(data, normalizedId, transactionOffset);
        maybeOpenModal(els.cashboxesModal, openModal);
        if (!previouslyShown || previouslyShown !== paintedCashboxBoundary(notification, normalizedId)) {
          scheduleCashboxNotificationAcknowledgement(loadContext, state.activeCashboxId);
        }
        return data;
      } catch (error) {
        if (error?.name === 'AbortError' || background || !current()) return null;
        els.cashboxDetailTitle.textContent = 'ОШИБКА ЗАГРУЗКИ';
        els.cashboxDetailMeta.textContent = error.message;
        els.cashboxTransactions.innerHTML = '<div class="cashboxes-empty">' + escapeHtml(error.message) + '</div>';
        maybeOpenModal(els.cashboxesModal, openModal);
        setStatus(error.message, true);
        return null;
      } finally {
        if (ownsLoadContext) finishCashboxesLoad(loadContext);
      }
    }

    async function loadMoreCashboxTransactions() {
      const cashboxId = String(state.activeCashbox?.cashbox?.id || state.activeCashboxId || '').trim();
      if (!cashboxId) return;
      await loadCashboxDetail(cashboxId, {
        offset: visibleCashboxTransactions().length,
        append: true,
      });
    }

    function scheduleCashboxDetailLoad(cashboxId, { openModal, loadContext }) {
      if (loadContext.detailScheduled) return;
      loadContext.detailScheduled = true;
      window.requestAnimationFrame(async () => {
        try {
          if (!isCurrentCashboxesLoad(loadContext) || !cashboxWorkspaceIsOpen() || state.activeCashboxId !== cashboxId) return;
          await loadCashboxDetail(cashboxId, { openModal, loadContext });
        } finally {
          finishCashboxesLoad(loadContext);
        }
      });
    }

    async function loadCashboxes(openModal = false, { deferDetail = false, consumeNotifications = false } = {}) {
      if (openModal) maybeOpenModal(els.cashboxesModal, true);
      const loadContext = beginCashboxesLoad();
      state.cashboxNotificationForOpen = null;
      try {
        resetCashboxDragState();
        const options = { retryRead: false, readController: loadContext.controller };
        const selected = state.activeCashboxId || '';
        let data;
        if (!state.mobileLite) {
          const path = '/api/get_cashbox?view=workspace&cashbox_id=' + encodeURIComponent(selected);
          try {
            data = await api(path, options);
          } catch (error) {
            // During version skew an older server may require an existing ID.
            if (![400, 404].includes(error?.status)) throw error;
          }
          if (!isCurrentCashboxesLoad(loadContext)) return null;
        }
        if (!distinctCashboxes(data?.cashboxes)) data = await api('/api/list_cashboxes?limit=200', options);
        if (!isCurrentCashboxesLoad(loadContext)) return null;
        const notification = data?.notification || null;
        const notificationUnavailable = !notification && data?.meta?.notification_unavailable === true;
        if (!notificationUnavailable && loadContext.notificationRevision === state.cashboxNotificationRevision) {
          applyCashboxNotification(notification);
          loadContext.notificationRevision = state.cashboxNotificationRevision;
        }
        state.cashboxes = Array.isArray(data?.cashboxes) ? data.cashboxes : [];
        state.cashboxesLoaded = true;
        state.cashboxesReferencesOnly = Boolean(data?.meta?.references_only);
        if (state.cashboxesReferencesOnly) {
          state.activeCashboxId = '';
          state.activeCashbox = null;
          renderMobileRepairOrderPaymentCashboxes();
          return data;
        }
        const nextId = state.cashboxes.some((item) => item.id === state.activeCashboxId)
          ? state.activeCashboxId
          : (state.cashboxes[0]?.id || '');
        if (consumeNotifications) prepareCashboxAcknowledgement(nextId, notification);
        if (nextId && cashboxViewHasPage(data, nextId)) {
          showCashboxPage(data.detail, nextId);
          scheduleCashboxNotificationAcknowledgement(loadContext, nextId);
          return data;
        }
        if (nextId) {
          if (deferDetail && state.mobileLite) {
            const summaryCashbox = state.cashboxes.find((item) => item.id === nextId) || null;
            state.activeCashboxId = nextId;
            state.activeCashbox = {
              cashbox: summaryCashbox,
              transactions: [],
              meta: summaryCashbox?.statistics || {},
              statistics: summaryCashbox?.statistics || {},
            };
            renderCashboxesList();
            renderCashboxDetail();
            els.cashboxTransactions.innerHTML = '<div class="cashboxes-empty">ЗАГРУЖАЮ ДВИЖЕНИЯ...</div>';
            maybeOpenModal(els.cashboxesModal, openModal);
            if (cashboxWorkspaceIsOpen()) {
              scheduleCashboxDetailLoad(nextId, { openModal, loadContext });
            }
            return data;
          }
          if (!await loadCashboxDetail(nextId, { openModal, loadContext })) return null;
          return data;
        }
        state.activeCashboxId = '';
        state.activeCashbox = null;
        state.cashboxesLoaded = true;
        renderCashboxesList();
        renderCashboxDetail();
        maybeOpenModal(els.cashboxesModal, openModal);
        scheduleCashboxNotificationAcknowledgement(loadContext, '');
        return data;
      } catch (error) {
        if (error?.name === 'AbortError' || !isCurrentCashboxesLoad(loadContext)) return null;
        state.cashboxesLoaded = false;
        els.cashboxesList.innerHTML = '<div class="cashboxes-empty">' + escapeHtml(error.message) + '</div>';
        state.activeCashboxId = '';
        state.activeCashbox = null;
        renderCashboxDetail();
        maybeOpenModal(els.cashboxesModal, openModal);
        setStatus(error.message, true);
        return null;
      } finally {
        if (!loadContext.detailScheduled) finishCashboxesLoad(loadContext);
      }
    }

    function openCashboxesModal() {
      if (!requireEmployeesCashboxesAccess()) return;
      maybeOpenModal(els.cashboxesModal, true);
      cashboxLoading();
      els.cashboxesList.innerHTML = '<div class="cashboxes-empty">ЗАГРУЖАЮ КАССЫ...</div>';
      loadCashboxes(false, { deferDetail: true, consumeNotifications: true });
    }




    async function reorderCashboxes(cashboxId, beforeCashboxId = '') {
      const normalizedId = String(cashboxId || '').trim();
      if (!normalizedId) return;
      const normalizedBeforeId = String(beforeCashboxId || '').trim();
      try {
        const data = await api('/api/reorder_cashboxes', {
          method: 'POST',
          body: {
            cashbox_id: normalizedId,
            before_cashbox_id: normalizedBeforeId || null,
            actor_name: state.actor,
            source: 'ui',
          },
        });
        if (Array.isArray(data?.cashboxes)) {
          state.cashboxes = data.cashboxes;
        } else {
          await loadCashboxes(false);
        }
        if (data?.cashbox?.id && state.activeCashbox?.cashbox?.id === data.cashbox.id) {
          state.activeCashbox.cashbox = data.cashbox;
          state.activeCashbox.statistics = data.cashbox.statistics || state.activeCashbox.statistics || {};
        } else if (state.activeCashbox?.cashbox?.id) {
          const activeCashbox = (Array.isArray(state.cashboxes) ? state.cashboxes : []).find((item) => item.id === state.activeCashbox.cashbox.id);
          if (activeCashbox) {
            state.activeCashbox.cashbox = activeCashbox;
            state.activeCashbox.statistics = activeCashbox.statistics || state.activeCashbox.statistics || {};
          }
        }
        renderCashboxesList();
        renderCashboxDetail();
        setStatus('ПОРЯДОК КАСС ИЗМЕНЕН.', false);
      } catch (error) {
        setStatus(String(error?.message || 'НЕ УДАЛОСЬ ИЗМЕНИТЬ ПОРЯДОК КАСС.'), true);
      } finally {
        resetCashboxDragState();
        state.cashboxDragIgnoreClicksUntil = Date.now() + 250;
        renderCashboxesList();
      }
    }

    async function handleCashboxesListClick(event) {
      if (Date.now() < finiteNonNegativeNumber(state.cashboxDragIgnoreClicksUntil)) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-cashbox-id]');
      if (!row) return;
      await loadCashboxDetail(row.dataset.cashboxId, { openModal: true });
    }

    async function handleCashboxesListKeydown(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-cashbox-id]');
      if (!row) return;
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      await loadCashboxDetail(row.dataset.cashboxId, { openModal: true });
    }

    function handleCashboxesListDragStart(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-cashbox-id]');
      if (!row) return;
      const cashboxId = String(row.dataset.cashboxId || '').trim();
      if (!cashboxId) return;
      state.cashboxDragId = cashboxId;
      state.cashboxDragIgnoreClicksUntil = 0;
      state.cashboxDropBeforeId = '';
      syncCashboxDragClasses();
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', cashboxId);
      }
    }

    function handleCashboxesListDragOver(event) {
      if (!state.cashboxDragId) return;
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const row = target.closest('[data-cashbox-id]');
      event.preventDefault();
      if (!row) {
        if ((Array.isArray(state.cashboxes) ? state.cashboxes.length : 0) > 0) {
          setCashboxDropBeforeId('__end__');
        }
        return;
      }
      const beforeId = cashboxDropBeforeIdFromRow(row, event.clientY);
      if (!beforeId) return;
      setCashboxDropBeforeId(beforeId);
    }

    async function handleCashboxesListDrop(event) {
      if (!state.cashboxDragId) return;
      event.preventDefault();
      const draggedId = String(state.cashboxDragId || '').trim();
      const beforeId = state.cashboxDropBeforeId === '__end__' ? '' : String(state.cashboxDropBeforeId || '').trim();
      if (!draggedId || draggedId === beforeId) {
        resetCashboxDragState();
        renderCashboxesList();
        return;
      }
      await reorderCashboxes(draggedId, beforeId);
    }

    function handleCashboxesListDragEnd() {
      resetCashboxDragState();
      state.cashboxDragIgnoreClicksUntil = Date.now() + 250;
      renderCashboxesList();
    }

    function refreshGptWallView() {
      loadGptWall(false);
    }

    async function archiveActiveCard() {
      if (state.cardFormStale) return setStatus(els.cardSaveConflict.textContent, true);
      const cardId = String(state.editingId || '').trim();
      if (!cardId) return;
      if (state.cardSaveInFlight || state.cardFilesMutationRequest || repairOrderNeedsVerification(cardId)) {
        setStatus('ДОЖДИТЕСЬ ЗАВЕРШЕНИЯ ОПЕРАЦИЙ С КАРТОЧКОЙ.', true);
        return;
      }
      const context = beginArchiveMutation(cardId, { requireActiveCard: true });
      if (!context) return;
      syncCardArchiveAction();
      try {
        const data = await api('/api/archive_card', {
          method: 'POST',
          body: { card_id: context.cardId, expected_updated_at: state.activeCard?.updated_at, actor_name: context.actorName, source: 'ui' },
        });
        if (!context.isCurrent()) return;
        const applied = Boolean(data?.card && applyArchivedCardPatch(data.card));
        if (!applied) await refreshSnapshot(true);
        if (context.cardWorkspaceCurrent()) {
          finishArchiveMutation(context);
          closeCardModal();
        }
      } catch (error) {
        if (!context.isCurrent()) return;
        const message = String(error?.message || '').trim();
        setStatus(archiveBlockedMessage(message), true);
      } finally {
        finishArchiveMutation(context);
      }
    }

    function archiveBlockedMessage(message) {
      const text = String(message || '').trim();
      if (text.includes('открыт заказ-наряд')) {
        return text + ' Закройте заказ-наряд или измените статус перед архивированием.';
      }
      return text || 'НЕ УДАЛОСЬ АРХИВИРОВАТЬ КАРТОЧКУ.';
    }

    async function restoreActiveCard() {
      const cardId = String(state.editingId || '').trim();
      if (!cardId) return;
      const isCurrent = captureCardEditingContext();
      const restored = await restoreCard(cardId);
      if (restored && isCurrent() && String(state.editingId || '').trim() === cardId) {
        closeCardModal();
      }
    }

    function openStickyModal(sticky = null) {
      if (state.stickyMutationRequest?.editor) return false;
      state.stickyEditorGeneration = (state.stickyEditorGeneration || 0) + 1;
      const existing = sticky || null;
      state.stickyDraft = existing;
      els.stickyModalTitle.textContent = existing ? ('СТИКЕР / ' + String(existing.id).slice(0, 8).toUpperCase()) : 'НОВЫЙ СТИКЕР';
      els.stickyText.value = existing?.text || '';
      const parts = secondsToParts(existing?.deadline_total_seconds ?? 4 * 3600);
      els.stickyDays.value = parts.days ?? 0;
      els.stickyHours.value = parts.hours ?? 4;
      pushModal('sticky', els.stickyModal);
      setTimeout(() => els.stickyText.focus(), 0);
    }

    function closeStickyModal() {
      if (state.stickyMutationRequest?.editor) return false;
      state.stickyEditorGeneration = (state.stickyEditorGeneration || 0) + 1;
      if (els.saveStickyButton) els.saveStickyButton.disabled = false;
      popModal('sticky');
      state.stickyDraft = null;
      return true;
    }

    function handleEmployeesModalOverlayClick(event) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target === els.employeeShiftAccrualButton) {
        openEmployeeShiftAccrualDialog();
        return;
      }
      if (target === els.employeeShiftAccrualCancelButton) {
        closeEmployeeShiftAccrualDialog();
        return;
      }
      if (target === els.employeeShiftAccrualConfirmButton) {
        handleEmployeeShiftAccrualConfirm();
        return;
      }
      const addButton = target.closest('[data-employee-incentive-add]');
      if (addButton instanceof HTMLElement) {
        const kind = String(addButton.dataset.employeeIncentiveAdd || '').trim();
        setEmployeeIncentiveActive(kind, true);
        return;
      }
      const removeButton = target.closest('[data-employee-incentive-remove]');
      if (removeButton instanceof HTMLElement) {
        if (removeButton.hasAttribute('disabled')) return;
        const kind = String(removeButton.dataset.employeeIncentiveRemove || '').trim();
        setEmployeeIncentiveActive(kind, false);
      }
    }

    function buildStickyPayload() {
      const { text, deadline } = stickyPayload();
      const sticky = state.stickyDraft;
      const placement = sticky?.id ? sticky : getStickyComposerPlacement();
      return {
        sticky_id: sticky?.id || null,
        text,
        deadline,
        x: sticky?.x ?? placement?.x ?? 0,
        y: sticky?.y ?? placement?.y ?? 0,
      };
    }

    function beginStickyMutation({ editor = false } = {}) {
      if (state.stickyMutationRequest) return null;
      const viewerContext = captureViewerRequestContext();
      const editorGeneration = state.stickyEditorGeneration || 0;
      const request = { editor };
      if (editor) {
        const controls = Array.from(els.stickyModal?.querySelectorAll('button, input, textarea') || []);
        const disabled = controls.map((control) => [control, control.disabled]);
        controls.forEach((control) => { control.disabled = true; });
        request.release = () => disabled.forEach(([control, value]) => { control.disabled = value; });
      }
      state.stickyMutationRequest = request;
      return {
        request,
        actorName: viewerContext.actorName,
        ownsRequest: () => state.stickyMutationRequest === request && viewerContext.isCurrent(),
        isCurrent: () => state.stickyMutationRequest === request
          && viewerContext.isCurrent()
          && (!editor || (
            state.stickyEditorGeneration === editorGeneration
            && isModalOpen('sticky')
          )),
      };
    }

    function finishStickyMutation(context) {
      if (!context?.ownsRequest()) return false;
      context.request.release?.();
      state.stickyMutationRequest = null;
      return true;
    }

    // @include sticky_mutations.js

    async function saveSticky() {
      const payload = buildStickyPayload();
      if (!payload.text) return setStatus('УКАЖИ ТЕКСТ СТИКЕРА.', true);
      const context = beginStickyMutation({ editor: true });
      if (!context) return;
      let completed = false;
      try {
        const { sticky_id, text, deadline, x, y } = payload;
        const body = sticky_id ? { sticky_id, text, deadline } : { text, x, y, deadline };
        const data = await persistStickyMutation(sticky_id ? '/api/update_sticky' : '/api/create_sticky', { ...body, actor_name: context.actorName, source: 'ui' }, context);
        completed = Boolean(data) && context.isCurrent();
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        if (finishStickyMutation(context) && completed) {
          closeStickyModal();
          setStatus('СТИКЕР СОХРАНЕН.', false);
        }
      }
    }

    async function removeSticky(stickyId) {
      const context = beginStickyMutation();
      if (!context) return;
      try {
        const data = await persistStickyMutation('/api/delete_sticky', { sticky_id: stickyId, actor_name: context.actorName, source: 'ui' }, context);
        if (data && context.isCurrent()) setStatus('СТИКЕР УДАЛЕН.', false);
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        finishStickyMutation(context);
      }
    }

    async function saveBoardScale() {
      const scale = normalizeBoardScale(finiteNumber(els.boardScaleInput.value, 100) / 100);
      applyBoardScale(scale, { syncInput: true });
      persistStoredBoardScale(scale);
      const body = {
        board_scale: scale,
        actor_name: state.actor,
        source: 'ui',
      };
      const data = await api('/api/update_board_settings', {
        method: 'POST',
        body,
      });
      if (data?.settings && typeof data.settings === 'object') {
        state.snapshot = state.snapshot && typeof state.snapshot === 'object' ? state.snapshot : {};
        state.snapshot.settings = data.settings;
      }
    }

    async function persistBoardScaleChange() {
      await saveBoardScale();
    }

    function beginStickyDrag(event) {
      if (state.stickyMutationRequest) return;
      if (event.button !== 0) return;
      if (!(event.target instanceof HTMLElement)) return;
      const sticky = event.target.closest('.sticky');
      if (!sticky || event.target.closest('.sticky__close')) return;
      const stickyId = sticky.dataset.stickyId;
      const current = (state.snapshot?.stickies || []).find((item) => item.id === stickyId);
      if (!current) return;
      state.stickyDrag = {
        active: true,
        pointerId: event.pointerId,
        stickyId,
        startX: finiteNonNegativeNumber(current.x),
        startY: finiteNonNegativeNumber(current.y),
        startClientX: event.clientX,
        startClientY: event.clientY,
        moved: false,
      };
      sticky.classList.add('is-dragging');
      event.preventDefault();
    }

    function moveStickyDrag(event) {
      const drag = state.stickyDrag;
      if (!drag.active || drag.pointerId !== event.pointerId) return;
      const scale = normalizeBoardScale(state.boardScale);
      const dx = event.clientX - drag.startClientX;
      const dy = event.clientY - drag.startClientY;
      if (!drag.moved && Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
      if (!drag.moved) return;
      const nextX = Math.max(0, Math.round(drag.startX + (dx / scale)));
      const nextY = Math.max(0, Math.round(drag.startY + (dy / scale)));
      const sticky = document.querySelector('.sticky[data-sticky-id="' + CSS.escape(drag.stickyId) + '"]');
      if (sticky) {
        sticky.style.left = stickyRenderPosition(nextX, scale) + 'px';
        sticky.style.top = stickyRenderPosition(nextY, scale) + 'px';
      }
      event.preventDefault();
    }

    async function endStickyDrag(event) {
      const drag = state.stickyDrag;
      if (!drag.active || drag.pointerId !== event.pointerId) return;
      const sticky = document.querySelector('.sticky[data-sticky-id="' + CSS.escape(drag.stickyId) + '"]');
      if (sticky) sticky.classList.remove('is-dragging');
      state.stickyDrag = {
        active: false,
        pointerId: null,
        stickyId: null,
        startX: 0,
        startY: 0,
        startClientX: 0,
        startClientY: 0,
        moved: false,
      };
      if (!drag.moved) return;
      const scale = normalizeBoardScale(state.boardScale);
      const dx = event.clientX - drag.startClientX;
      const dy = event.clientY - drag.startClientY;
      const nextX = Math.max(0, Math.round(drag.startX + (dx / scale)));
      const nextY = Math.max(0, Math.round(drag.startY + (dy / scale)));
      const context = beginStickyMutation();
      if (!context) return;
      try {
        await persistStickyMutation('/api/move_sticky', { sticky_id: drag.stickyId, x: nextX, y: nextY, actor_name: context.actorName, source: 'ui' }, context);
      } catch (error) {
        if (context.isCurrent()) setStatus(error.message, true);
      } finally {
        finishStickyMutation(context);
      }
    }

    async function uploadProvidedFiles(files) {
      const selectedFiles = Array.from(files || []).filter(Boolean);
      if (!selectedFiles.length) return null;
      if (!requireSavedCardForFiles({ syncDropzone: true })) return null;
      if (state.cardSaveInFlight) {
        setStatus('ДОЖДИТЕСЬ СОХРАНЕНИЯ КАРТОЧКИ.', true);
        return null;
      }
      const context = beginCardFilesMutation();
      if (!context) return null;
      const ownerKey = JSON.stringify([state.viewerStateGeneration, state.operatorSessionToken, state.cardEditingGeneration || 0, context.cardId]);
      const signature = JSON.stringify(selectedFiles.map((file) => [file.name, file.size, file.type, file.lastModified]));
      let checkpoint = state.cardFileUploadCheckpoint;
      if (!checkpoint || checkpoint.ownerKey !== ownerKey || checkpoint.signature !== signature) {
        if (checkpoint?.effect) {
          setStatus('ПРЕДЫДУЩАЯ ЗАГРУЗКА НЕ ПОДТВЕРЖДЕНА. ПОВТОР ОСТАНОВЛЕН.', true);
          finishCardFilesMutation(context);
          return null;
        }
        checkpoint = { ownerKey, signature, receipts: [], uncertain: false };
        state.cardFileUploadCheckpoint = checkpoint;
      }
      context.filesReadbackMatches = (card) => checkpoint.receipts.filter(Boolean).every((id) => findCardAttachment(card, id));
      let attemptedWrites = 0;
      let completedWrites = checkpoint.receipts.filter(Boolean).length;
      let readback = null;
      try {
        const guard = await ensureBoardModule('card_save');
        if (!context.isCurrent()) return null;
        if (checkpoint.uncertain) {
          readback = await refreshActiveCardFiles(context);
          throw new Error('РЕЗУЛЬТАТ ПОСЛЕДНЕЙ ЗАГРУЗКИ НЕ ПОДТВЕРЖДЁН. ПОВТОР ОСТАНОВЛЕН; ПРОВЕРЬТЕ СПИСОК ФАЙЛОВ.');
        }
        if (!checkpoint.initialIds) checkpoint.initialIds = guard.cardFileUploadInitialIds(state.activeCard, context.cardId);
        if (checkpoint.effect) guard.beginCardFileUpload(context.cardId, checkpoint.effect);
        const normalizedFiles = selectedFiles.map((file) => normalizeUploadableAttachmentFile(file));
        for (let index = 0; index < normalizedFiles.length; index += 1) {
          const file = normalizedFiles[index];
          if (!context.isCurrent()) return null;
          const buffer = await file.arrayBuffer();
          if (!context.isCurrent()) return null;
          const receipt = checkpoint.receipts[index];
          if (receipt) {
            const { blob } = await fetchAttachmentBlob(withAccessToken(attachmentDownloadPath(context.cardId, receipt)));
            const saved = new Uint8Array(await blob.arrayBuffer());
            const current = new Uint8Array(buffer);
            if (!context.isCurrent()) return null;
            if (saved.length !== current.length || !saved.every((value, offset) => value === current[offset])) {
              throw new Error('ВЫБРАННЫЙ ФАЙЛ ИЗМЕНИЛСЯ. ВЫБЕРИТЕ НЕЗАВЕРШЁННЫЕ ФАЙЛЫ ОТДЕЛЬНО.');
            }
            continue;
          }
          const base64 = arrayBufferToBase64(buffer);
          checkpoint.effect = guard.beginCardFileUpload(context.cardId, checkpoint.effect);
          attemptedWrites += 1;
          let data;
          try {
            data = await cardFilesApi('/api/add_card_attachment', {
              method: 'POST',
              body: {
                card_id: context.cardId,
                actor_name: context.actorName,
                source: 'ui',
                file_name: file.name,
                mime_type: normalizeAttachmentMimeType(file.type) || attachmentMimeTypeFromExtension(attachmentExtension(file.name)) || 'application/octet-stream',
                content_base64: base64,
              },
            });
            if (!guard.cardFileUploadReceipt(data, context.cardId, checkpoint.initialIds, checkpoint.receipts)) throw new Error('СЕРВЕР НЕ ПОДТВЕРДИЛ СОХРАНЕНИЕ ФАЙЛА.');
          } catch (error) {
            if (!guard.cardFileUploadErrorIsDefinite(error)) checkpoint.uncertain = true;
            else if (!completedWrites && guard.finishCardFileUpload(checkpoint.effect)) checkpoint.effect = null;
            throw error;
          }
          if (!context.isCurrent()) return null;
          checkpoint.receipts[index] = data.attachment.id;
          completedWrites += 1;
        }
        const card = await refreshActiveCardFiles(context);
        if (!card || !context.isCurrent()) return null;
        if (checkpoint.effect && !guard.finishCardFileUpload(checkpoint.effect)) throw new Error('НЕ УДАЛОСЬ СНЯТЬ ЗАЩИТУ ЗАГРУЗКИ. ПОВТОР ОСТАНОВЛЕН.');
        state.cardJournalLoadedFor = '';
        state.cardFileUploadCheckpoint = null;
        setStatus(normalizedFiles.length > 1 ? 'ФАЙЛЫ ЗАГРУЖЕНЫ.' : 'ФАЙЛ ЗАГРУЖЕН.', false);
        await refreshSnapshot(true);
        return completedWrites;
      } catch (error) {
        if (!context.ownsRequest()) return null;
        if (!readback && (attemptedWrites || completedWrites)) {
          try {
            readback = await refreshActiveCardFiles(context);
          } catch (_) {
            readback = null;
          }
        }
        if (!context.isCurrent()) return null;
        const progress = completedWrites ? (' СОХРАНЕНО: ' + completedWrites + ' ИЗ ' + selectedFiles.length + '.') : '';
        const retryWarning = attemptedWrites
          ? (checkpoint.uncertain
            ? ' РЕЗУЛЬТАТ ЗАПИСИ НЕ ОПРЕДЕЛЕН. ПОВТОР ОСТАНОВЛЕН.'
            : (readback ? ' ПОВТОРИТЕ С ТЕМ ЖЕ НАБОРОМ ФАЙЛОВ.' : ' ПРОВЕРЬТЕ СПИСОК ФАЙЛОВ.'))
          : '';
        setStatus(String(error?.message || 'НЕ УДАЛОСЬ ЗАГРУЗИТЬ ФАЙЛ.') + progress + retryWarning, true);
        return null;
      } finally {
        if (finishCardFilesMutation(context)) {
          if (String(els.fileInput?.value || '') === context.inputValue) els.fileInput.value = '';
          els.fileDropzone.classList.remove('is-active');
        }
      }
    }

    async function uploadFiles() {
      return uploadProvidedFiles(els.fileInput.files);
    }

    // @include shared_files_workspace.js
    async function addRepairOrderRowFromButton(section, event) {
      event.preventDefault();
      event.stopPropagation();
      await addRepairOrderRow(section);
    }

    function handleRepairOrderModalInput(event) {
      updateRepairOrderRowAmounts(event.target);
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target === els.repairOrderDate || target === els.repairOrderOpenedAt) target.setCustomValidity('');
      if (target.matches('[data-repair-order-cell="executor_id"]')) {
        target.dataset.changed = 'true';
        const row = target.closest('tr[data-repair-order-row]');
        if (row instanceof HTMLElement) {
          row.dataset.repairOrderSalaryMode = '';
          row.dataset.repairOrderBaseSalary = '';
          row.dataset.repairOrderWorkPercent = '';
          row.dataset.repairOrderSalaryAmount = '';
          row.dataset.repairOrderSalaryAccruedAt = '';
          if (state.repairOrderWorkSalaryRow === row && els.repairOrderWorkSalaryMeta) {
            const normalized = readRepairOrderRowElement(row);
            els.repairOrderWorkSalaryMeta.textContent = normalized.executor_name ? ('ИСПОЛНИТЕЛЬ: ' + normalized.executor_name) : 'ИСПОЛНИТЕЛЬ НЕ ВЫБРАН';
          }
        }
      }
      const rows = target.closest('tr[data-repair-order-row]') ? syncRepairOrderTotals() : null;
      scheduleRepairOrderSaveDirtyStateSync(rows);
    }

    function saveRepairOrderDraft() {
      return saveRepairOrder(false);
    }

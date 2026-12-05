import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    title: qsTr("Koin — Personal Finance")
    width: 1220
    height: 800
    minimumWidth: 740
    minimumHeight: 560

    component MoneyField: Controls.TextField {
        id: mField
        property bool _updating: false
        placeholderText: "0" + Qt.locale().decimalPoint + "00"
        horizontalAlignment: TextInput.AlignRight
        inputMethodHints: Qt.ImhDigitsOnly

        function formatCents(cents) {
            var c = Math.max(0, Math.round(Number(cents || 0)));
            var intPart = Math.floor(c / 100);
            var decPart = c % 100;
            var loc = Qt.locale();
            var intStr = String(intPart).replace(/\B(?=(\d{3})+(?!\d))/g, loc.groupSeparator);
            var decStr = decPart < 10 ? ("0" + decPart) : String(decPart);
            return intStr + loc.decimalPoint + decStr;
        }

        function setAmount(val) {
            _updating = true;
            if (val === null || val === undefined || val === "") {
                text = "";
            } else {
                var num = Math.abs(Number(val));
                text = isNaN(num) ? "" : formatCents(Math.round(num * 100));
            }
            _updating = false;
        }

        function amountValue() {
            var digits = (text || "").replace(/\D/g, "");
            if (digits.length === 0) return 0.0;
            return (parseInt(digits, 10) || 0) / 100.0;
        }

        onTextEdited: {
            if (_updating) return;
            _updating = true;
            var digits = (text || "").replace(/\D/g, "");
            if (digits.length > 12) digits = digits.slice(0, 12);
            if (digits.length === 0) {
                text = "";
            } else {
                text = formatCents(parseInt(digits, 10) || 0);
            }
            cursorPosition = text.length;
            _updating = false;
        }
    }

    component DatePickerButton: Controls.Button {
        id: dpBtn
        property string dateStr: ""
        property int viewYear: 2026
        property int viewMonth: 1
        signal datePicked(string newDate)

        icon.name: "view-calendar"
        text: dateStr.length > 0 ? dateStr : backend.datePlaceholder

        function pad2(n) { return n < 10 ? ("0" + n) : String(n); }
        function parseCurrent() {
            var p = backend.parseDateParts((dateStr || "").trim());
            if (p && p.length === 3) {
                viewMonth = Math.max(1, Math.min(12, p[1]));
                viewYear = p[0];
            } else {
                var now = new Date();
                viewYear = now.getFullYear();
                viewMonth = now.getMonth() + 1;
            }
        }
        function buildCells() {
            var firstWd = new Date(viewYear, viewMonth - 1, 1).getDay(); // 0=Sun..6=Sat
            var offset = (firstWd + 6) % 7; // Mon=0..Sun=6
            var daysInMonth = new Date(viewYear, viewMonth, 0).getDate();
            var arr = [];
            for (var i = 0; i < offset; i++) arr.push(0);
            for (var d = 1; d <= daysInMonth; d++) arr.push(d);
            while (arr.length % 7 !== 0) arr.push(0);
            return arr;
        }
        function monthLabel() {
            return backend.monthYearLabel(viewYear, viewMonth);
        }
        function stepMonth(delta) {
            var m = viewMonth + delta;
            var y = viewYear;
            while (m > 12) { m -= 12; y += 1; }
            while (m < 1) { m += 12; y -= 1; }
            viewMonth = m;
            viewYear = y;
        }

        onClicked: {
            parseCurrent();
            dpPopup.open();
        }

        Controls.Popup {
            id: dpPopup
            modal: true
            focus: true
            padding: 10
            width: 270
            y: dpBtn.height + 4

            ColumnLayout {
                width: parent.width
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    Controls.ToolButton { icon.name: "go-previous"; onClicked: dpBtn.stepMonth(-1) }
                    Controls.Label { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; font.bold: true; text: dpBtn.monthLabel() }
                    Controls.ToolButton { icon.name: "go-next"; onClicked: dpBtn.stepMonth(1) }
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: 7
                    columnSpacing: 2
                    rowSpacing: 2
                    Repeater {
                        model: { var loc = Qt.locale(); var names = []; for (var i = 1; i <= 7; i++) names.push(loc.dayName(i % 7, Locale.NarrowFormat)); return names; }
                        delegate: Controls.Label { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; opacity: 0.65; font.pointSize: Kirigami.Theme.smallFont.pointSize; text: modelData }
                    }
                    Repeater {
                        model: dpBtn.buildCells()
                        delegate: Controls.Button {
                            Layout.fillWidth: true
                            implicitHeight: 28
                            visible: modelData > 0
                            enabled: modelData > 0
                            text: modelData > 0 ? String(modelData) : ""
                            property string cellStr: modelData > 0 ? backend.formatDateParts(dpBtn.viewYear, dpBtn.viewMonth, modelData) : ""
                            highlighted: cellStr === dpBtn.dateStr
                            flat: !highlighted
                            onClicked: {
                                dpBtn.dateStr = cellStr;
                                dpBtn.datePicked(cellStr);
                                dpPopup.close();
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Controls.Button {
                        text: qsTr("Today")
                        flat: true
                        onClicked: {
                            var today = backend.currentDateStr();
                            dpBtn.dateStr = today;
                            dpBtn.datePicked(today);
                            dpPopup.close();
                        }
                    }
                    Item { Layout.fillWidth: true }
                    Controls.Button { text: qsTr("Close"); flat: true; onClicked: dpPopup.close() }
                }
            }
        }
    }

    component DateTimePickerRow: RowLayout {
        id: dtRow
        spacing: 6
        signal edited()

        function pad2(n) { return n < 10 ? ("0" + n) : String(n); }
        function dateTimeStr() {
            return dtDateBtn.dateStr + " " + pad2(dtHourSpin.value) + ":" + pad2(dtMinSpin.value);
        }
        function setDateTime(str) {
            var s = (str || "").trim();
            var parts = s.split(/\s+/);
            dtDateBtn.dateStr = (parts.length > 0 && parts[0]) ? parts[0] : backend.currentDateStr();
            var t = (parts.length > 1 && parts[1]) ? parts[1] : backend.currentTimeStr();
            var hm = t.split(":");
            dtHourSpin.value = hm.length > 0 ? Math.max(0, Math.min(23, parseInt(hm[0], 10) || 0)) : 0;
            dtMinSpin.value = hm.length > 1 ? Math.max(0, Math.min(59, parseInt(hm[1], 10) || 0)) : 0;
        }

        DatePickerButton {
            id: dtDateBtn
            onDatePicked: dtRow.edited()
        }
        Controls.SpinBox {
            id: dtHourSpin
            from: 0
            to: 23
            editable: true
            implicitWidth: 74
            textFromValue: function(value) { return dtRow.pad2(value); }
            onValueModified: dtRow.edited()
        }
        Controls.Label { text: ":"; font.bold: true }
        Controls.SpinBox {
            id: dtMinSpin
            from: 0
            to: 59
            editable: true
            implicitWidth: 74
            textFromValue: function(value) { return dtRow.pad2(value); }
            onValueModified: dtRow.edited()
        }
        Controls.Button {
            text: qsTr("Now")
            flat: true
            onClicked: {
                dtRow.setDateTime(backend.currentDateTimeStr());
                dtRow.edited();
            }
        }
    }

    component TitleAutocompleteField: Controls.TextField {
        id: acField
        property string txKind: ""
        property var suggestions: []
        property int highlightedIdx: -1
        signal suggestionPicked(string pickedTitle, string pickedCategory)

        function closeSuggestions() {
            suggestions = [];
            highlightedIdx = -1;
            acPopup.close();
        }

        function applySuggestion(item) {
            if (!item) return;
            text = item.title || "";
            cursorPosition = text.length;
            suggestionPicked(item.title || "", item.category || "");
            closeSuggestions();
        }

        onTextEdited: {
            var q = (text || "").trim();
            if (q.length === 0) {
                closeSuggestions();
                return;
            }
            var list = backend.suggestTitles(q, txKind);
            suggestions = list || [];
            highlightedIdx = -1;
            if (suggestions.length > 0 && activeFocus) {
                acPopup.open();
            } else {
                acPopup.close();
            }
        }

        onActiveFocusChanged: {
            if (!activeFocus && !acPopup.hovered) {
                acPopup.close();
            }
        }

        Keys.onDownPressed: function(event) {
            if (suggestions.length > 0) {
                if (!acPopup.visible) acPopup.open();
                highlightedIdx = Math.min(suggestions.length - 1, highlightedIdx + 1);
                event.accepted = true;
            }
        }
        Keys.onUpPressed: function(event) {
            if (acPopup.visible && suggestions.length > 0) {
                highlightedIdx = Math.max(0, highlightedIdx - 1);
                event.accepted = true;
            }
        }
        Keys.onReturnPressed: function(event) {
            if (acPopup.visible && highlightedIdx >= 0 && highlightedIdx < suggestions.length) {
                applySuggestion(suggestions[highlightedIdx]);
                event.accepted = true;
            }
        }
        Keys.onEscapePressed: function(event) {
            if (acPopup.visible) {
                closeSuggestions();
                event.accepted = true;
            }
        }

        Controls.Popup {
            id: acPopup
            y: acField.height + 2
            width: Math.max(acField.width, 260)
            padding: 4
            focus: false
            modal: false
            closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutsideParent
            property bool hovered: false

            contentItem: ColumnLayout {
                spacing: 2
                Repeater {
                    model: acField.suggestions
                    delegate: Controls.ItemDelegate {
                        Layout.fillWidth: true
                        highlighted: index === acField.highlightedIdx
                        onClicked: acField.applySuggestion(modelData)
                        contentItem: RowLayout {
                            spacing: 8
                            Controls.Label {
                                text: modelData.title
                                font.bold: true
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Controls.Label {
                                visible: (modelData.category || "").length > 0
                                text: modelData.category || ""
                                opacity: 0.65
                                font.pointSize: Kirigami.Theme.smallFont.pointSize
                            }
                        }
                    }
                }
            }
        }
    }

    onClosing: function(close) {
        if (backend.minimizeToTray && backend.trayAvailable) {
            close.accepted = false;
            root.hide();
        } else {
            Qt.quit();
        }
    }

    property int currentTab: 0
    property string txKindToCreate: "expense"
    property int editingRecordId: -1
    property int editingWalletId: -1
    property bool customRangeOpen: false
    property bool settingsDirty: false
    property string pendingBackupDir: backend.backupDir
    property int selectedCalDay: 0
    property var selectedCalItems: []
    property var selectedCalSummary: ({ income: 0, expense: 0, net: 0, tx_count: 0, sched_count: 0 })

    function openWalletDialog(w) {
        if (w) {
            root.editingWalletId = w.id;
            wNameField.text = w.name || "";
            wInitField.setAmount(w.initial_amount || 0);
            wColorField.text = w.color || "#3daee9";
            wCurrField.text = w.currency || root.defaultCurrencyCode();
            wHiddenCheck.checked = !!w.is_hidden;
            wArchivedCheck.checked = !!w.is_archived;
            wExcludeReportsCheck.checked = !!w.exclude_from_reports;
        } else {
            root.editingWalletId = -1;
            wNameField.text = "";
            wInitField.setAmount(0);
            wColorField.text = "#3daee9";
            wCurrField.text = root.defaultCurrencyCode();
            wHiddenCheck.checked = false;
            wArchivedCheck.checked = false;
            wExcludeReportsCheck.checked = false;
        }
        walletDialog.open();
    }

    function formatMoney(val) {
        if (backend.privacyMode) return backend.currencySymbol + " •••••";
        var n = Number(val || 0);
        var s = Math.abs(n).toLocaleCurrencyString(Qt.locale(), backend.currencySymbol);
        return (n < 0 && Math.abs(n) >= 0.005 ? "-" : "") + s;
    }

    // Compact money label for chart axes and calendar cells: symbol + rounded integer
    function formatMoneyShort(val) {
        var n = Math.round(Number(val || 0));
        return (n < 0 ? "-" : "") + backend.currencySymbol + " " + Math.abs(n).toLocaleString(Qt.locale(), 'f', 0);
    }

    function defaultCurrencyCode() {
        return backend.currencyCode || Qt.locale().currencySymbol(Locale.CurrencyIsoCode) || "USD";
    }

    property int editingVaultId: -1
    property int movingVaultId: -1
    property string movingVaultKind: "deposit"
    property string movingVaultName: ""

    function splitDateTimeParts(dtStr) {
        var s = (dtStr || "").trim();
        var parts = s.split(/\s+/);
        var d = parts.length > 0 && parts[0] ? parts[0] : backend.currentDateStr();
        var t = parts.length > 1 && parts[1] ? parts[1] : backend.currentTimeStr();
        return { date: d, time: t };
    }

    function openNewTxDialog(kind, presetWalletId) {
        root.editingRecordId = -1;
        root.txKindToCreate = kind || "expense";
        txTitleField.text = "";
        txTitleField.closeSuggestions();
        txAmountField.setAmount("");
        txDescField.text = "";
        txTagsField.text = "";
        txDateTimePicker.setDateTime(backend.currentDateTimeStr());
        txDateErrorLabel.text = "";
        if (presetWalletId !== undefined && presetWalletId >= 0) {
            var ws = backend.wallets;
            for (var i = 0; i < ws.length; i++) {
                if (ws[i].id === presetWalletId) { txWalletCombo.currentIndex = i; break; }
            }
        }
        txDialog.open();
    }

    function openEditTxDialog(rec) {
        root.editingRecordId = rec.id;
        root.txKindToCreate = rec.kind;
        txTitleField.text = rec.title || "";
        txTitleField.closeSuggestions();
        txAmountField.setAmount(rec.amount || 0);
        txDescField.text = rec.description || "";
        txTagsField.text = rec.tags || "";
        txDateTimePicker.setDateTime(rec.date_str);
        txDateErrorLabel.text = "";

        var ws = backend.wallets;
        for (var i = 0; i < ws.length; i++) {
            if (ws[i].id === rec.wallet_id) txWalletCombo.currentIndex = i;
            if (ws[i].id === rec.transfer_wallet_id) txDestWalletCombo.currentIndex = i;
        }
        var cats = rec.kind === "income" ? backend.incomeCategories : backend.expenseCategories;
        for (var j = 0; j < cats.length; j++) {
            if (cats[j].name === rec.category) { txCategoryCombo.currentIndex = j; break; }
        }
        txDialog.open();
    }

    function openVaultDialog(v) {
        if (v) {
            root.editingVaultId = v.id;
            vaultNameField.text = v.name || "";
            vaultInitialField.setAmount(v.balance || 0);
            vaultInitialField.enabled = false;
            vaultGoalField.setAmount(v.goal > 0 ? v.goal : "");
            vaultDialog.selectedColor = v.color || "#8e44ad";
            vaultNotesField.text = v.notes || "";
        } else {
            root.editingVaultId = -1;
            vaultNameField.text = "";
            vaultInitialField.setAmount(0);
            vaultInitialField.enabled = true;
            vaultGoalField.setAmount("");
            vaultDialog.selectedColor = "#8e44ad";
            vaultNotesField.text = "";
        }
        vaultDialog.open();
    }

    function openVaultMoveDialog(v, kind) {
        root.movingVaultId = v.id;
        root.movingVaultKind = kind;
        root.movingVaultName = v.name || qsTr("Vault");
        vaultMoveAmountField.setAmount("");
        vaultMoveNoteField.text = "";
        vaultMoveDateTime.setDateTime(backend.currentDateTimeStr());
        vaultMoveErrorLabel.text = "";
        vaultMoveWalletCombo.currentIndex = 0;
        vaultMoveDialog.open();
    }

    function parsedTagList() {
        return (txTagsField.text || "").split(",").map(function(s) { return s.trim().replace(/^#/, ""); }).filter(function(s) { return s.length > 0; });
    }

    function isTagSelected(tag) {
        var cur = parsedTagList();
        var low = tag.toLowerCase();
        for (var i = 0; i < cur.length; i++) {
            if (cur[i].toLowerCase() === low) return true;
        }
        return false;
    }

    function toggleTagInField(tag) {
        var cur = parsedTagList();
        var low = tag.toLowerCase();
        var foundIdx = -1;
        for (var i = 0; i < cur.length; i++) {
            if (cur[i].toLowerCase() === low) { foundIdx = i; break; }
        }
        if (foundIdx >= 0) cur.splice(foundIdx, 1);
        else cur.push(tag);
        txTagsField.text = cur.join(", ");
    }

    function commitTagsInput() {
        var cur = parsedTagList();
        for (var i = 0; i < cur.length; i++) {
            backend.addTag(cur[i]);
        }
        txTagsField.text = cur.join(", ");
    }

    Connections {
        target: backend
        function onStatusMessage(msg, isError) {
            root.showPassiveNotification(msg, isError ? "long" : "short");
        }
        function onBackupPasswordRequired(filePath) {
            backupPasswordDialog.mode = "import";
            backupPasswordDialog.targetPath = filePath;
            backupPwdField.text = "";
            backupPwdConfirmField.text = "";
            backupPwdErrorLabel.text = "";
            backupPasswordDialog.open();
        }
        function onRecoveryEmailResult(ok, msg) {
            recEmailStatusLabel.text = msg;
            recEmailStatusLabel.color = ok ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.negativeTextColor;
        }
    }

    function openFileDialog(mode) {
        sharedFileDialog.mode = mode;
        if (mode === "import") {
            sharedFileDialog.title = qsTr("Import Backup (Koin or Oinkoin Format)");
            sharedFileDialog.fileMode = FileDialog.OpenFile;
            sharedFileDialog.defaultSuffix = "json";
            sharedFileDialog.nameFilters = [qsTr("Koin or Oinkoin backups") + " (*.json *.kbackup.enc)", qsTr("All files") + " (*)"];
        } else if (mode === "exportBackup") {
            sharedFileDialog.title = qsTr("Export Backup (.kbackup.json, .kbackup.enc or _obackup.json)");
            sharedFileDialog.fileMode = FileDialog.SaveFile;
            sharedFileDialog.defaultSuffix = "json";
            sharedFileDialog.nameFilters = [qsTr("Encrypted Koin backup") + " (*.kbackup.enc)", qsTr("Koin backup") + " (*.kbackup.json)", qsTr("Oinkoin backup") + " (*_obackup.json)"];
        } else if (mode === "resetSave") {
            sharedFileDialog.title = qsTr("Save Recovery File (.kreset)");
            sharedFileDialog.fileMode = FileDialog.SaveFile;
            sharedFileDialog.defaultSuffix = "kreset";
            sharedFileDialog.nameFilters = [qsTr("Koin reset file") + " (*.kreset)"];
        } else if (mode === "resetLoad") {
            sharedFileDialog.title = qsTr("Select Recovery File (.kreset)");
            sharedFileDialog.fileMode = FileDialog.OpenFile;
            sharedFileDialog.defaultSuffix = "kreset";
            sharedFileDialog.nameFilters = [qsTr("Koin reset file") + " (*.kreset)", qsTr("All files") + " (*)"];
        } else if (mode === "csv") {
            sharedFileDialog.title = qsTr("Export CSV Report");
            sharedFileDialog.fileMode = FileDialog.SaveFile;
            sharedFileDialog.defaultSuffix = "csv";
            sharedFileDialog.nameFilters = ["CSV (*.csv)"];
        } else if (mode === "xlsx") {
            sharedFileDialog.title = qsTr("Export Excel Spreadsheet (.xlsx)");
            sharedFileDialog.fileMode = FileDialog.SaveFile;
            sharedFileDialog.defaultSuffix = "xlsx";
            sharedFileDialog.nameFilters = [qsTr("Excel spreadsheet") + " (*.xlsx)"];
        } else {
            sharedFileDialog.title = qsTr("Generate Detailed PDF Report");
            sharedFileDialog.fileMode = FileDialog.SaveFile;
            sharedFileDialog.defaultSuffix = "pdf";
            sharedFileDialog.nameFilters = [qsTr("PDF document") + " (*.pdf)"];
        }
        sharedFileDialog.open();
    }

    FileDialog {
        id: sharedFileDialog
        property string mode: "import"
        onAccepted: {
            var p = selectedFile.toString();
            if (mode === "import") backend.importBackupFile(p);
            else if (mode === "exportBackup") {
                if (p.toLowerCase().endsWith(".kbackup.enc") || (selectedNameFilter && selectedNameFilter.toString().indexOf("kbackup.enc") >= 0)) {
                    backupPasswordDialog.mode = "export";
                    backupPasswordDialog.targetPath = p;
                    backupPwdField.text = "";
                    backupPwdConfirmField.text = "";
                    backupPwdErrorLabel.text = "";
                    backupPasswordDialog.open();
                } else {
                    backend.exportBackupFile(p);
                }
            } else if (mode === "resetSave") {
                var code = backend.generateResetFile(p);
                if (code) {
                    resetCodeDisplayLabel.text = code;
                    resetCodeResultDialog.open();
                }
            } else if (mode === "resetLoad") {
                var loadedCode = backend.readResetCodeFromFile(p);
                if (loadedCode) {
                    recCodeField.text = loadedCode;
                }
            } else if (mode === "csv") backend.exportCsvReport(p);
            else if (mode === "xlsx") backend.exportXlsxReport(p);
            else if (mode === "pdf") backend.exportPdfReport(p, true);
            else if (mode === "pdf_summary") backend.exportPdfReport(p, false);
        }
    }
    FolderDialog {
        id: backupFolderDialog
        title: qsTr("Choose Folder for Automatic Backups")
        onAccepted: {
            root.pendingBackupDir = selectedFolder.toString().replace("file://", "");
            root.settingsDirty = true;
        }
    }

    // Menu de Exportação Organizado (específico para conta quando no Detalhe da Conta)
    Controls.Menu {
        id: exportMenu
        Controls.MenuItem {
            text: backend.selectedWalletId >= 0 ? qsTr("Export CSV Statement (%1)").arg(backend.selectedWalletDetail.name || qsTr("Account")) : qsTr("Export General CSV Report (.csv)")
            icon.name: "text-csv"
            onTriggered: root.openFileDialog("csv")
        }
        Controls.MenuItem {
            text: backend.selectedWalletId >= 0 ? qsTr("Export Statement Spreadsheet (.xlsx — %1)").arg(backend.selectedWalletDetail.name || qsTr("Account")) : qsTr("Export General Spreadsheet (.xlsx)")
            icon.name: "x-office-spreadsheet"
            onTriggered: root.openFileDialog("xlsx")
        }
        Controls.MenuItem {
            text: backend.selectedWalletId >= 0 ? qsTr("Generate Detailed PDF Statement with Transactions (%1)").arg(backend.selectedWalletDetail.name || qsTr("Account")) : qsTr("Generate PDF Report with Transactions (.pdf)")
            icon.name: "application-pdf"
            onTriggered: root.openFileDialog("pdf")
        }
        Controls.MenuItem {
            text: backend.selectedWalletId >= 0 ? qsTr("Generate PDF Summary without Transactions (%1)").arg(backend.selectedWalletDetail.name || qsTr("Account")) : qsTr("Generate PDF Summary without Transactions (.pdf)")
            icon.name: "application-pdf"
            onTriggered: root.openFileDialog("pdf_summary")
        }
    }

    // ---------------- Diálogo: Novo / Editar Lançamento ----------------
    Kirigami.Dialog {
        id: txDialog
        title: root.editingRecordId >= 0 ? qsTr("Edit Transaction") : qsTr("New Transaction")
        preferredWidth: Math.min(root.width * 0.9, Kirigami.Units.gridUnit * 32)
        padding: Kirigami.Units.largeSpacing
        standardButtons: Kirigami.Dialog.NoButton

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing

            Controls.TabBar {
                Layout.fillWidth: true
                currentIndex: root.txKindToCreate === "expense" ? 0 : (root.txKindToCreate === "income" ? 1 : 2)
                onCurrentIndexChanged: root.txKindToCreate = currentIndex === 0 ? "expense" : (currentIndex === 1 ? "income" : "transfer")
                Controls.TabButton { text: qsTr("Expense") }
                Controls.TabButton { text: qsTr("Income") }
                Controls.TabButton { text: qsTr("Transfer") }
            }

            Kirigami.FormLayout {
                Layout.fillWidth: true

                TitleAutocompleteField {
                    id: txTitleField
                    Kirigami.FormData.label: qsTr("Title:")
                    txKind: root.txKindToCreate
                    placeholderText: root.txKindToCreate === "transfer" ? qsTr("e.g. Transfer between accounts") : qsTr("e.g. Groceries / Tuition")
                    onSuggestionPicked: function(pickedTitle, pickedCategory) {
                        if (pickedCategory && root.txKindToCreate !== "transfer") {
                            var cats = root.txKindToCreate === "income" ? backend.incomeCategories : backend.expenseCategories;
                            for (var j = 0; j < cats.length; j++) {
                                if (cats[j].name === pickedCategory) { txCategoryCombo.currentIndex = j; break; }
                            }
                        }
                    }
                }
                MoneyField {
                    id: txAmountField
                    Kirigami.FormData.label: qsTr("Amount (%1):").arg(backend.currencySymbol)
                }
                Controls.ComboBox {
                    id: txWalletCombo
                    Kirigami.FormData.label: root.txKindToCreate === "transfer" ? qsTr("From:") : qsTr("Wallet:")
                    model: backend.wallets
                    textRole: "name"
                }
                Controls.ComboBox {
                    id: txDestWalletCombo
                    visible: root.txKindToCreate === "transfer"
                    Kirigami.FormData.label: qsTr("To:")
                    model: backend.wallets
                    textRole: "name"
                }
                Controls.ComboBox {
                    id: txCategoryCombo
                    visible: root.txKindToCreate !== "transfer"
                    Kirigami.FormData.label: qsTr("Category:")
                    model: root.txKindToCreate === "income" ? backend.incomeCategories : backend.expenseCategories
                    textRole: "name"
                }
                DateTimePickerRow {
                    id: txDateTimePicker
                    Kirigami.FormData.label: qsTr("Date & Time:")
                    Layout.fillWidth: true
                    onEdited: txDateErrorLabel.text = ""
                }
                Controls.Label {
                    id: txDateErrorLabel
                    visible: text.length > 0
                    color: Kirigami.Theme.negativeTextColor
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                }
                Controls.TextField {
                    id: txDescField
                    Kirigami.FormData.label: qsTr("Description:")
                    placeholderText: qsTr("Notes or details")
                }
                Controls.TextField {
                    id: txTagsField
                    Kirigami.FormData.label: qsTr("Tags:")
                    placeholderText: qsTr("Type and press Enter (or click the chips below)")
                    onAccepted: root.commitTagsInput()
                }
                Controls.Label {
                    visible: txTagsField.activeFocus || txTagsField.text.length > 0
                    text: qsTr("Tip: press Enter to confirm/create the #tags you typed.")
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.72
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                Controls.TextField {
                    id: newInlineTagField
                    Layout.fillWidth: true
                    placeholderText: qsTr("Create a new #tag and press Enter...")
                    onAccepted: {
                        var t = newInlineTagField.text.trim().replace(/^#/, "");
                        if (t.length > 0) {
                            backend.addTag(t);
                            if (!root.isTagSelected(t)) root.toggleTagInField(t);
                            newInlineTagField.text = "";
                        }
                    }
                }
                Controls.Button {
                    text: qsTr("Create #")
                    icon.name: "list-add"
                    onClicked: {
                        var t = newInlineTagField.text.trim().replace(/^#/, "");
                        if (t.length > 0) {
                            backend.addTag(t);
                            if (!root.isTagSelected(t)) root.toggleTagInField(t);
                            newInlineTagField.text = "";
                        }
                    }
                }
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6
                visible: backend.availableTags.length > 0
                Repeater {
                    model: backend.availableTags
                    delegate: Rectangle {
                        id: tagChip
                        property bool selected: {
                            var _dep = txTagsField.text;
                            return root.isTagSelected(modelData);
                        }
                        implicitWidth: chipRow.implicitWidth + 18
                        implicitHeight: 28
                        radius: 14
                        color: selected ? Kirigami.Theme.highlightColor : Kirigami.Theme.alternateBackgroundColor
                        border.color: selected ? Kirigami.Theme.highlightColor : Qt.rgba(0.5, 0.5, 0.5, 0.45)
                        border.width: 1

                        RowLayout {
                            id: chipRow
                            anchors.centerIn: parent
                            spacing: 4
                            Controls.Label {
                                visible: tagChip.selected
                                text: "✓"
                                color: "#ffffff"
                                font.bold: true
                                font.pointSize: Kirigami.Theme.smallFont.pointSize
                            }
                            Controls.Label {
                                text: "#" + modelData
                                color: tagChip.selected ? "#ffffff" : Kirigami.Theme.textColor
                                font.bold: tagChip.selected
                                font.pointSize: Kirigami.Theme.smallFont.pointSize
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.toggleTagInField(modelData)
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Kirigami.Units.smallSpacing
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: txDialog.close() }
                Controls.Button {
                    text: root.editingRecordId >= 0 ? qsTr("Update") : qsTr("Save")
                    highlighted: true
                    onClicked: {
                        var amt = txAmountField.amountValue();
                        if (isNaN(amt) || amt <= 0) {
                            root.showPassiveNotification(qsTr("Enter a valid amount."), "short");
                            return;
                        }
                        var combinedDt = txDateTimePicker.dateTimeStr();
                        var dtErr = backend.validateDateTime(combinedDt);
                        if (dtErr.length > 0) {
                            txDateErrorLabel.text = dtErr;
                            return;
                        }
                        var wList = backend.wallets;
                        var wid = wList.length > 0 ? wList[Math.max(0, txWalletCombo.currentIndex)].id : 1;
                        var destId = wList.length > 0 ? wList[Math.max(0, txDestWalletCombo.currentIndex)].id : wid;
                        var cats = root.txKindToCreate === "income" ? backend.incomeCategories : backend.expenseCategories;
                        var catName = cats.length > 0 ? cats[Math.max(0, txCategoryCombo.currentIndex)].name : "";
                        if (root.editingRecordId >= 0) {
                            backend.editTransaction(root.editingRecordId, root.txKindToCreate, amt, wid, txTitleField.text, catName, destId, combinedDt, txDescField.text, txTagsField.text);
                        } else {
                            backend.addTransaction(root.txKindToCreate, amt, wid, txTitleField.text, catName, destId, combinedDt, txDescField.text, txTagsField.text);
                        }
                        txDialog.close();
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Colar CSV ----------------
    Kirigami.Dialog {
        id: csvDialog
        title: qsTr("Import Transactions from CSV")
        preferredWidth: Math.min(root.width * 0.92, Kirigami.Units.gridUnit * 34)
        padding: Kirigami.Units.largeSpacing
        standardButtons: Kirigami.Dialog.NoButton

        property string previewInfo: qsTr("Paste CSV lines (e.g. Date;Title;Amount;Type;Category)")

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.Label {
                Layout.fillWidth: true
                text: qsTr("Accepts comma, semicolon or tab separators. Negative = expense, positive = income, or a Type column (income/expense/transfer).")
                wrapMode: Text.WordWrap
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                opacity: 0.8
            }
            RowLayout {
                Layout.fillWidth: true
                Controls.Label { text: qsTr("Wallet:") }
                Controls.ComboBox { id: csvWalletCombo; Layout.fillWidth: true; model: backend.wallets; textRole: "name" }
                Controls.Label { text: qsTr("Transfer to:") }
                Controls.ComboBox { id: csvDestCombo; Layout.fillWidth: true; model: backend.wallets; textRole: "name" }
            }
            Controls.ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 170
                Controls.TextArea {
                    id: csvTextArea
                    placeholderText: qsTr("%1;Groceries;-150.40;expense;Food\n%1;Salary;3500.00;income;Salary").arg(backend.formatDateParts(2026, 11, 20))
                    onTextChanged: csvDialog.previewInfo = backend.previewCsvPaste(text)
                }
            }
            Controls.Label { Layout.fillWidth: true; text: csvDialog.previewInfo; font.bold: true }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: csvDialog.close() }
                Controls.Button {
                    text: qsTr("Import CSV")
                    highlighted: true
                    onClicked: {
                        var wList = backend.wallets;
                        var wid = wList.length > 0 ? wList[Math.max(0, csvWalletCombo.currentIndex)].id : 1;
                        var did = wList.length > 0 ? wList[Math.max(0, csvDestCombo.currentIndex)].id : wid;
                        backend.importCsvPaste(csvTextArea.text, wid, did);
                        csvTextArea.text = "";
                        csvDialog.close();
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Novo Agendamento ----------------
    Kirigami.Dialog {
        id: schedDialog
        title: qsTr("New Scheduled / Recurring Transaction")
        preferredWidth: Math.min(root.width * 0.9, Kirigami.Units.gridUnit * 28)
        padding: Kirigami.Units.largeSpacing
        standardButtons: Kirigami.Dialog.NoButton

        property string schedKind: "expense"

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Controls.TabBar {
                Layout.fillWidth: true
                currentIndex: schedDialog.schedKind === "expense" ? 0 : (schedDialog.schedKind === "income" ? 1 : 2)
                onCurrentIndexChanged: schedDialog.schedKind = currentIndex === 0 ? "expense" : (currentIndex === 1 ? "income" : "transfer")
                Controls.TabButton { text: qsTr("Expense") }
                Controls.TabButton { text: qsTr("Income") }
                Controls.TabButton { text: qsTr("Transfer") }
            }
            Kirigami.FormLayout {
                Layout.fillWidth: true
                TitleAutocompleteField {
                    id: schedTitleField
                    Kirigami.FormData.label: qsTr("Description:")
                    txKind: schedDialog.schedKind
                    placeholderText: qsTr("e.g. Tuition, Rent")
                    onSuggestionPicked: function(pickedTitle, pickedCategory) {
                        if (pickedCategory && schedDialog.schedKind !== "transfer") {
                            var cats = schedDialog.schedKind === "income" ? backend.incomeCategories : backend.expenseCategories;
                            for (var j = 0; j < cats.length; j++) {
                                if (cats[j].name === pickedCategory) { schedCatCombo.currentIndex = j; break; }
                            }
                        }
                    }
                }
                MoneyField { id: schedAmountField; Kirigami.FormData.label: qsTr("Amount (%1):").arg(backend.currencySymbol) }
                Controls.ComboBox { id: schedWalletCombo; Kirigami.FormData.label: qsTr("Wallet:"); model: backend.wallets; textRole: "name" }
                Controls.ComboBox { id: schedDestCombo; visible: schedDialog.schedKind === "transfer"; Kirigami.FormData.label: qsTr("To:"); model: backend.wallets; textRole: "name" }
                Controls.ComboBox { id: schedCatCombo; visible: schedDialog.schedKind !== "transfer"; Kirigami.FormData.label: qsTr("Category:"); model: schedDialog.schedKind === "income" ? backend.incomeCategories : backend.expenseCategories; textRole: "name" }
                DatePickerButton { id: schedDateField; Kirigami.FormData.label: qsTr("Next Date:"); dateStr: backend.currentDateStr() }
                Controls.ComboBox {
                    id: schedFreqCombo
                    Kirigami.FormData.label: qsTr("Frequency:")
                    model: [{ label: qsTr("Monthly"), value: "monthly" }, { label: qsTr("Once"), value: "once" }, { label: qsTr("Weekly"), value: "weekly" }, { label: qsTr("Biweekly"), value: "biweekly" }, { label: qsTr("Yearly"), value: "yearly" }]
                    textRole: "label"
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: schedDialog.close() }
                Controls.Button {
                    text: qsTr("Schedule")
                    highlighted: true
                    onClicked: {
                        var amt = schedAmountField.amountValue();
                        if (isNaN(amt) || amt <= 0) return;
                        var wList = backend.wallets;
                        var wid = wList.length > 0 ? wList[Math.max(0, schedWalletCombo.currentIndex)].id : 1;
                        var destId = wList.length > 0 ? wList[Math.max(0, schedDestCombo.currentIndex)].id : wid;
                        var cats = schedDialog.schedKind === "income" ? backend.incomeCategories : backend.expenseCategories;
                        var catName = cats.length > 0 ? cats[Math.max(0, schedCatCombo.currentIndex)].name : "";
                        var freqs = ["monthly", "once", "weekly", "biweekly", "yearly"];
                        backend.addSchedule(schedDialog.schedKind, amt, wid, schedTitleField.text, catName, destId, schedDateField.dateStr, freqs[Math.max(0, schedFreqCombo.currentIndex)]);
                        schedTitleField.text = ""; schedAmountField.setAmount("");
                        schedDialog.close();
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Criar / Editar Carteira ----------------
    Kirigami.Dialog {
        id: walletDialog
        title: root.editingWalletId >= 0 ? qsTr("Edit Wallet") : qsTr("New Wallet")
        preferredWidth: Math.min(root.width * 0.9, Kirigami.Units.gridUnit * 28)
        padding: Kirigami.Units.largeSpacing
        standardButtons: Kirigami.Dialog.NoButton

        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Kirigami.FormLayout {
                Layout.fillWidth: true
                Controls.TextField { id: wNameField; Kirigami.FormData.label: qsTr("Name:"); placeholderText: qsTr("e.g. Checking account, Cash, Savings") }
                MoneyField { id: wInitField; Kirigami.FormData.label: qsTr("Initial Balance (%1):").arg(backend.currencySymbol) }
                Controls.TextField { id: wCurrField; Kirigami.FormData.label: qsTr("Currency:"); placeholderText: root.defaultCurrencyCode() }
                RowLayout {
                    Kirigami.FormData.label: qsTr("Color:")
                    Rectangle { width: 22; height: 22; radius: 4; color: wColorField.text || "#3daee9"; border.color: "#888" }
                    Controls.TextField { id: wColorField; Layout.fillWidth: true; placeholderText: "#3daee9" }
                }
                RowLayout {
                    Kirigami.FormData.label: qsTr("Suggestions:")
                    spacing: 6
                    Repeater {
                        model: ["#3daee9", "#27ae60", "#da4453", "#f67400", "#9b59b6", "#1abc9c"]
                        delegate: Rectangle {
                            width: 22; height: 22; radius: 11; color: modelData
                            border.color: wColorField.text === modelData ? "#ffffff" : "transparent"; border.width: 2
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: wColorField.text = modelData }
                        }
                    }
                }
                Controls.CheckBox { id: wHiddenCheck; Kirigami.FormData.label: qsTr("Visibility:"); text: qsTr("Hide from consolidated balance") }
                Controls.CheckBox { id: wExcludeReportsCheck; Kirigami.FormData.label: qsTr("Reports:"); text: qsTr("Benefit / transit card (exclude from reports, balance and savings)") }
                Controls.CheckBox { id: wArchivedCheck; visible: root.editingWalletId >= 0; Kirigami.FormData.label: qsTr("Archive:"); text: qsTr("Archive wallet (hidden from lists)") }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: walletDialog.close() }
                Controls.Button {
                    text: root.editingWalletId >= 0 ? qsTr("Update") : qsTr("Create")
                    highlighted: true
                    onClicked: {
                        var initVal = wInitField.amountValue();
                        if (root.editingWalletId >= 0) {
                            backend.editWallet(root.editingWalletId, wNameField.text, initVal, wColorField.text, wCurrField.text, wHiddenCheck.checked, wArchivedCheck.checked, wExcludeReportsCheck.checked);
                        } else {
                            backend.addWallet(wNameField.text, initVal, wColorField.text, wCurrField.text, wHiddenCheck.checked, wExcludeReportsCheck.checked);
                        }
                        walletDialog.close();
                    }
                }
            }
        }
    }

    // ---------------- Barra Lateral Recolhível ----------------
    globalDrawer: Kirigami.GlobalDrawer {
        id: drawer
        title: "Koin"
        titleIcon: appIconSource
        isMenu: false
        collapsible: true
        modal: root.width < 920

        actions: [
            Kirigami.Action { text: qsTr("Summary"); icon.name: "view-financial-account"; checked: root.currentTab === 0; onTriggered: { backend.closeWalletDetail(); root.currentTab = 0; } },
            Kirigami.Action { text: qsTr("Wallets"); icon.name: "wallet-open"; checked: root.currentTab === 8; onTriggered: root.currentTab = 8 },
            Kirigami.Action { text: qsTr("Vaults"); icon.name: "security-high"; checked: root.currentTab === 10; onTriggered: root.currentTab = 10 },
            Kirigami.Action { text: qsTr("Transactions"); icon.name: "view-list-details"; checked: root.currentTab === 1; onTriggered: root.currentTab = 1 },
            Kirigami.Action { text: qsTr("Calendar"); icon.name: "view-calendar-month"; checked: root.currentTab === 6; onTriggered: root.currentTab = 6 },
            Kirigami.Action { separator: true },
            Kirigami.Action { text: qsTr("Scheduled"); icon.name: "view-calendar-upcoming-events"; checked: root.currentTab === 2; onTriggered: root.currentTab = 2 },
            Kirigami.Action { text: qsTr("Budgets"); icon.name: "view-financial-budget"; checked: root.currentTab === 9; onTriggered: root.currentTab = 9 },
            Kirigami.Action { text: qsTr("Forecasts"); icon.name: "office-chart-line"; checked: root.currentTab === 3; onTriggered: root.currentTab = 3 },
            Kirigami.Action { text: qsTr("Investments"); icon.name: "office-chart-area"; checked: root.currentTab === 4; onTriggered: root.currentTab = 4 },
            Kirigami.Action { separator: true },
            Kirigami.Action { text: qsTr("Behavior & AI"); icon.name: "view-statistics"; checked: root.currentTab === 5; onTriggered: root.currentTab = 5 },
            Kirigami.Action { text: qsTr("Settings"); icon.name: "configure"; checked: root.currentTab === 7; onTriggered: root.currentTab = 7 }
        ]
    }

    // ---------------- Página Principal ----------------
    pageStack.initialPage: Kirigami.Page {
        title: [
            backend.selectedWalletId >= 0 ? qsTr("Account: %1").arg(backend.selectedWalletDetail.name || "") : qsTr("Financial Summary"),
            qsTr("Transactions"),
            qsTr("Scheduled & Recurring"),
            qsTr("Cash Flow Forecast"),
            qsTr("Investment Forecast"),
            qsTr("Behavior & Insights"),
            qsTr("Financial Calendar"),
            qsTr("Settings & System"),
            qsTr("Wallets & Accounts"),
            qsTr("Monthly Budgets"),
            qsTr("Vaults (Separate Reserves)")
        ][root.currentTab]

        actions: [
            Kirigami.Action { text: qsTr("New Transaction"); icon.name: "list-add"; onTriggered: root.openNewTxDialog("expense", backend.selectedWalletId) },
            Kirigami.Action {
                text: backend.privacyMode ? qsTr("Show Balances") : qsTr("Hide Balances")
                icon.name: backend.privacyMode ? "view-visible" : "view-hidden"
                onTriggered: backend.togglePrivacyMode()
            },
            Kirigami.Action {
                text: qsTr("Lock")
                icon.name: "object-locked"
                visible: backend.lockEnabled
                onTriggered: backend.lockNow()
            },
            Kirigami.Action {
                text: qsTr("Export ▾")
                icon.name: "document-export"
                visible: root.currentTab === 0 || root.currentTab === 1 || root.currentTab === 5
                onTriggered: exportMenu.popup()
            }
        ]

        ColumnLayout {
            anchors.fill: parent
            spacing: Kirigami.Units.smallSpacing

            // Barra fixa e limpa de Período (ComboBox compacto + Personalizado opcional)
            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                visible: root.currentTab === 0 || root.currentTab === 5

                Controls.Label { text: qsTr("Period:"); font.bold: true }
                Controls.ComboBox {
                    id: periodCombo
                    Layout.preferredWidth: 185
                    model: [
                        { label: qsTr("Current Month"), days: -2 },
                        { label: qsTr("Last %1 days").arg(7), days: 7 },
                        { label: qsTr("Last %1 days").arg(14), days: 14 },
                        { label: qsTr("Last %1 days").arg(30), days: 30 },
                        { label: qsTr("Last %1 days").arg(60), days: 60 },
                        { label: qsTr("Last %1 days").arg(90), days: 90 },
                        { label: qsTr("All Time"), days: -1 },
                        { label: qsTr("Custom..."), days: 0 }
                    ]
                    textRole: "label"
                    currentIndex: {
                        var map = { "-2": 0, "7": 1, "14": 2, "30": 3, "60": 4, "90": 5, "-1": 6, "0": 7 };
                        var idx = map[String(backend.periodDays)];
                        return idx !== undefined ? idx : 0;
                    }
                    onActivated: {
                        var item = model[currentIndex];
                        if (item.days === 0) {
                            root.customRangeOpen = true;
                        } else {
                            root.customRangeOpen = false;
                            backend.setPeriod(item.days, "", "");
                        }
                    }
                }
                DatePickerButton { id: pStartField; visible: root.customRangeOpen; dateStr: backend.customStart || backend.currentDateStr() }
                Controls.Label { text: qsTr("to"); visible: root.customRangeOpen }
                DatePickerButton { id: pEndField; visible: root.customRangeOpen; dateStr: backend.customEnd || backend.currentDateStr() }
                Controls.Button { text: qsTr("Apply"); visible: root.customRangeOpen; highlighted: true; onClicked: backend.setPeriod(0, pStartField.dateStr, pEndField.dateStr) }
                Item { Layout.fillWidth: true }
                Controls.Label {
                    text: backend.behavior.period_label || ""
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    opacity: 0.72
                }
            }

            Loader {
                id: tabLoader
                Layout.fillWidth: true
                Layout.fillHeight: true
                active: root.visible
                sourceComponent: [compTab0, compTab1, compTab2, compTab3, compTab4, compTab5, compTab6, compTab7, compTab8, compTab9, compTab10][root.currentTab]
                onLoaded: backend.trimMemory()
            }
        }
    }

    Component {
        id: compTab0

                // ============================================================
                // ABA 0: RESUMO (ou DETALHE DA CONTA SELECIONADA)
                // ============================================================
                Controls.ScrollView {
                    id: summaryScroll
                    clip: true
                    contentWidth: availableWidth
                    // Largura implícita fixa: evita loop implicitWidth ↔ availableWidth dentro do Loader
                    implicitWidth: Kirigami.Units.gridUnit * 20

                    ColumnLayout {
                        width: summaryScroll.availableWidth
                        spacing: Kirigami.Units.largeSpacing

                        // Visão Detalhe da Conta
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: backend.selectedWalletId >= 0
                            spacing: Kirigami.Units.largeSpacing

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.mediumSpacing
                                Controls.Button {
                                    text: qsTr("← Back to Summary")
                                    icon.name: "go-previous"
                                    onClicked: backend.closeWalletDetail()
                                }
                                Rectangle { width: 12; height: 24; radius: 4; color: backend.selectedWalletDetail.color || "#3daee9" }
                                Kirigami.Heading { level: 2; text: backend.selectedWalletDetail.name || ""; elide: Text.ElideRight; Layout.fillWidth: true }
                                Controls.Button {
                                    text: qsTr("Export Statement ▾")
                                    icon.name: "document-export"
                                    onClicked: exportMenu.popup()
                                }
                                Controls.Button {
                                    text: qsTr("Add to This Account")
                                    icon.name: "list-add"
                                    highlighted: true
                                    onClicked: root.openNewTxDialog("expense", backend.selectedWalletId)
                                }
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: width > 780 ? 4 : 2
                                columnSpacing: Kirigami.Units.mediumSpacing
                                rowSpacing: Kirigami.Units.mediumSpacing

                                Kirigami.AbstractCard {
                                    Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true
                                    contentItem: ColumnLayout {
                                        spacing: 4
                                        Controls.Label { text: qsTr("Account Balance"); opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Kirigami.Heading { level: 2; text: root.formatMoney(backend.selectedWalletDetail.balance); elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                }
                                Kirigami.AbstractCard {
                                    Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true
                                    contentItem: ColumnLayout {
                                        spacing: 4
                                        Controls.Label { text: qsTr("Income (%1)").arg((backend.selectedWalletDetail.behavior || {}).period_label || "-"); opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Kirigami.Heading { level: 2; text: root.formatMoney((backend.selectedWalletDetail.behavior || {}).total_income); color: Kirigami.Theme.positiveTextColor; elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                }
                                Kirigami.AbstractCard {
                                    Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true
                                    contentItem: ColumnLayout {
                                        spacing: 4
                                        Controls.Label { text: qsTr("Expenses (%1)").arg((backend.selectedWalletDetail.behavior || {}).period_label || "-"); opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Kirigami.Heading { level: 2; text: root.formatMoney((backend.selectedWalletDetail.behavior || {}).total_expense); color: Kirigami.Theme.negativeTextColor; elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                }
                                Kirigami.AbstractCard {
                                    Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true
                                    contentItem: ColumnLayout {
                                        spacing: 2
                                        Controls.Label { text: qsTr("Fixed / Variable"); opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Controls.Label { text: qsTr("Fixed: %1").arg(root.formatMoney((backend.selectedWalletDetail.behavior || {}).fixed_expense_total)); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Controls.Label { text: qsTr("Variable: %1").arg(root.formatMoney((backend.selectedWalletDetail.behavior || {}).variable_expense_total)); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                }
                            }

                            Kirigami.Heading { level: 3; text: qsTr("Account Activity") }
                            Kirigami.PlaceholderMessage {
                                Layout.fillWidth: true
                                visible: (backend.selectedWalletDetail.records || []).length === 0
                                text: qsTr("No activity in this account")
                            }
                            Repeater {
                                model: backend.selectedWalletDetail.records || []
                                delegate: Kirigami.AbstractCard {
                                    Layout.fillWidth: true
                                    contentItem: RowLayout {
                                        spacing: Kirigami.Units.mediumSpacing
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 2
                                            Controls.Label { text: modelData.is_fixed ? qsTr("%1 [Fixed]").arg(modelData.title) : modelData.title; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                            Controls.Label { text: modelData.category + " • " + modelData.date_str + (modelData.tags ? " • #" + modelData.tags : ""); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.72; elide: Text.ElideRight; Layout.fillWidth: true }
                                        }
                                        Controls.Label {
                                            text: (modelData.kind === "income" ? "+ " : (modelData.kind === "expense" ? "- " : "")) + root.formatMoney(modelData.amount)
                                            font.bold: true
                                            horizontalAlignment: Text.AlignRight
                                            Layout.minimumWidth: 110
                                            color: modelData.kind === "income" ? Kirigami.Theme.positiveTextColor : (modelData.kind === "transfer" ? Kirigami.Theme.highlightColor : Kirigami.Theme.negativeTextColor)
                                        }
                                    }
                                }
                            }
                        }

                        // Visão Geral Consolidada
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: backend.selectedWalletId < 0
                            spacing: Kirigami.Units.largeSpacing

                            GridLayout {
                                Layout.fillWidth: true
                                columns: width > 780 ? 4 : 2
                                columnSpacing: Kirigami.Units.mediumSpacing
                                rowSpacing: Kirigami.Units.mediumSpacing

                                Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Consolidated Balance"); opacity: 0.7 } Kirigami.Heading { level: 2; text: root.formatMoney(backend.totalBalance); color: backend.totalBalance >= 0 ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.negativeTextColor } } }
                                Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Income (%1)").arg(backend.behavior.period_label || "-"); opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true } Kirigami.Heading { level: 2; text: root.formatMoney(backend.behavior.total_income); color: Kirigami.Theme.positiveTextColor } } }
                                Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Expenses (%1)").arg(backend.behavior.period_label || "-"); opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true } Kirigami.Heading { level: 2; text: root.formatMoney(backend.behavior.total_expense); color: Kirigami.Theme.negativeTextColor } } }
                                Kirigami.AbstractCard {
                                    Layout.fillWidth: true
                                    contentItem: ColumnLayout {
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Controls.Label { text: qsTr("Savings Rate"); opacity: 0.7; Layout.fillWidth: true }
                                            Controls.ToolButton {
                                                icon.name: "help-about"
                                                flat: true
                                                implicitWidth: 22
                                                implicitHeight: 22
                                                Controls.ToolTip.visible: hovered
                                                Controls.ToolTip.delay: 150
                                                Controls.ToolTip.text: qsTr("Indicator: (Income − Expenses) ÷ Income in the selected period.\nCapped at -100% when expenses are 2× or more of the period's income (lower limit to avoid distortion).")
                                            }
                                        }
                                        Kirigami.Heading { level: 2; text: Number(backend.behavior.overall_savings_rate || 0).toLocaleString(Qt.locale(), "f", 1) + "%"; color: (backend.behavior.overall_savings_rate || 0) >= 15 ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.neutralTextColor }
                                    }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                Kirigami.Heading { level: 3; text: qsTr("Wallets"); Layout.fillWidth: true }
                                Controls.Label { text: qsTr("Click an account to see its individual summary"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.7 }
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: width > 820 ? 3 : 2
                                columnSpacing: Kirigami.Units.mediumSpacing
                                rowSpacing: Kirigami.Units.mediumSpacing

                                Repeater {
                                    model: (backend.wallets || []).filter(function(w) { return !w.exclude_from_reports; })
                                    delegate: Kirigami.AbstractCard {
                                        Layout.fillWidth: true
                                        contentItem: MouseArea {
                                            implicitHeight: walletRow.implicitHeight
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: backend.openWalletDetail(modelData.id)
                                            RowLayout {
                                                id: walletRow
                                                anchors.fill: parent
                                                Rectangle { width: 10; height: 34; radius: 4; color: modelData.color }
                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 2
                                                    Controls.Label { text: modelData.is_hidden ? qsTr("%1 (hidden)").arg(modelData.name) : modelData.name; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                                    Controls.Label { text: root.formatMoney(modelData.balance); color: modelData.balance >= 0 ? Kirigami.Theme.textColor : Kirigami.Theme.negativeTextColor }
                                                }
                                                Kirigami.Icon { source: "go-next"; implicitWidth: 16; implicitHeight: 16; opacity: 0.5 }
                                            }
                                        }
                                    }
                                }
                            }

                            Kirigami.Heading {
                                level: 3
                                text: qsTr("Benefit / Transit Accounts (excluded from reports)")
                                visible: (backend.wallets || []).some(function(w) { return !!w.exclude_from_reports; })
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                visible: (backend.wallets || []).some(function(w) { return !!w.exclude_from_reports; })
                                columns: width > 820 ? 3 : 2
                                columnSpacing: Kirigami.Units.mediumSpacing
                                rowSpacing: Kirigami.Units.mediumSpacing

                                Repeater {
                                    model: (backend.wallets || []).filter(function(w) { return !!w.exclude_from_reports; })
                                    delegate: Kirigami.AbstractCard {
                                        Layout.fillWidth: true
                                        opacity: 0.88
                                        contentItem: MouseArea {
                                            implicitHeight: utilWalletRow.implicitHeight
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: backend.openWalletDetail(modelData.id)
                                            RowLayout {
                                                id: utilWalletRow
                                                anchors.fill: parent
                                                Rectangle { width: 10; height: 34; radius: 4; color: modelData.color }
                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 2
                                                    Controls.Label { text: qsTr("%1 (Benefit/Transit)").arg(modelData.name); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                                    Controls.Label { text: root.formatMoney(modelData.balance); color: modelData.balance >= 0 ? Kirigami.Theme.textColor : Kirigami.Theme.negativeTextColor }
                                                }
                                                Kirigami.Icon { source: "go-next"; implicitWidth: 16; implicitHeight: 16; opacity: 0.5 }
                                            }
                                        }
                                    }
                                }
                            }

                            Kirigami.Heading { level: 3; text: qsTr("Monthly Flow (Green: Income | Red: Expenses)") }
                            Kirigami.AbstractCard {
                                Layout.fillWidth: true
                                implicitHeight: 230
                                contentItem: Canvas {
                                    anchors.fill: parent
                                    property var series: backend.behavior.monthly_series || []
                                    onSeriesChanged: requestPaint()
                                    onWidthChanged: requestPaint()
                                    onHeightChanged: requestPaint()
                                    onPaint: {
                                        var ctx = getContext("2d");
                                        ctx.clearRect(0, 0, width, height);
                                        var data = series;
                                        if (!data || data.length === 0) return;
                                        var padL = 62, padR = 16, padT = 18, padB = 28;
                                        var chartW = Math.max(10, width - padL - padR);
                                        var chartH = Math.max(10, height - padT - padB);
                                        var maxV = 100;
                                        for (var i = 0; i < data.length; i++) maxV = Math.max(maxV, data[i].income, data[i].expense);
                                        ctx.strokeStyle = Qt.rgba(0.5, 0.5, 0.5, 0.25);
                                        ctx.fillStyle = Kirigami.Theme.textColor;
                                        ctx.font = "9px sans-serif";
                                        ctx.textAlign = "right";
                                        for (var g = 0; g <= 4; g++) {
                                            var y = padT + (chartH * g / 4);
                                            ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(width - padR, y); ctx.stroke();
                                            ctx.fillText(root.formatMoneyShort(maxV * (1 - g / 4)), padL - 6, y + 3);
                                        }
                                        var groupW = chartW / data.length;
                                        var barW = Math.max(4, Math.min(20, groupW * 0.34));
                                        for (var j = 0; j < data.length; j++) {
                                            var xc = padL + groupW * (j + 0.5);
                                            var hInc = (data[j].income / maxV) * chartH;
                                            var hExp = (data[j].expense / maxV) * chartH;
                                            ctx.fillStyle = Kirigami.Theme.positiveTextColor; ctx.fillRect(xc - barW - 1, padT + chartH - hInc, barW, hInc);
                                            ctx.fillStyle = Kirigami.Theme.negativeTextColor; ctx.fillRect(xc + 1, padT + chartH - hExp, barW, hExp);
                                            ctx.fillStyle = Kirigami.Theme.textColor; ctx.textAlign = "center"; ctx.fillText(data[j].label, xc, height - 8);
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab1

                // ============================================================
                // ABA 1: LANÇAMENTOS
                // ============================================================
                ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Controls.ComboBox {
                            id: filterKindCombo
                            model: [{ label: qsTr("All"), value: "all" }, { label: qsTr("Expenses"), value: "expense" }, { label: qsTr("Income", "filter: income entries (plural)"), value: "income" }, { label: qsTr("Transfers"), value: "transfer" }]
                            textRole: "label"
                            onCurrentIndexChanged: {
                                var vals = ["all", "expense", "income", "transfer"];
                                var wid = filterWalletCombo.currentIndex <= 0 ? -1 : backend.wallets[filterWalletCombo.currentIndex - 1].id;
                                backend.setFilter(vals[currentIndex], searchField.text, wid);
                            }
                        }
                        Controls.ComboBox {
                            id: filterWalletCombo
                            model: {
                                var arr = [{ id: -1, name: qsTr("All wallets") }];
                                var ws = backend.wallets;
                                for (var i = 0; i < ws.length; i++) arr.push(ws[i]);
                                return arr;
                            }
                            textRole: "name"
                            onCurrentIndexChanged: {
                                var vals = ["all", "expense", "income", "transfer"];
                                var wid = currentIndex <= 0 ? -1 : backend.wallets[currentIndex - 1].id;
                                backend.setFilter(vals[Math.max(0, filterKindCombo.currentIndex)], searchField.text, wid);
                            }
                        }
                        Kirigami.SearchField {
                            id: searchField
                            Layout.fillWidth: true
                            placeholderText: qsTr("Search by title, description, category, tag or wallet...")
                            onTextChanged: {
                                var vals = ["all", "expense", "income", "transfer"];
                                var wid = filterWalletCombo.currentIndex <= 0 ? -1 : backend.wallets[filterWalletCombo.currentIndex - 1].id;
                                backend.setFilter(vals[Math.max(0, filterKindCombo.currentIndex)], text, wid);
                            }
                        }
                        Controls.Button {
                            text: qsTr("Paste CSV")
                            icon.name: "edit-paste"
                            onClicked: csvDialog.open()
                        }
                    }

                    Controls.ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true

                        ListView {
                            id: txListView
                            clip: true
                            reuseItems: true
                            cacheBuffer: 160
                            spacing: Kirigami.Units.smallSpacing
                            rightMargin: 12
                            model: backend.filteredRecords
                            footer: Controls.Button {
                                visible: backend.hasMoreRecords
                                width: Math.max(100, txListView.width - 16)
                                text: qsTr("Load More Transactions (+100)")
                                icon.name: "view-more-horizontal-symbolic"
                                onClicked: backend.loadMoreRecords()
                            }

                            delegate: Kirigami.AbstractCard {
                                width: Math.max(100, txListView.width - 16)
                                contentItem: RowLayout {
                                    spacing: Kirigami.Units.smallSpacing
                                    Kirigami.Icon {
                                        source: modelData.kind === "income" ? "go-up" : (modelData.kind === "transfer" ? "exchange-positions" : "go-down")
                                        color: modelData.kind === "income" ? Kirigami.Theme.positiveTextColor : (modelData.kind === "transfer" ? Kirigami.Theme.highlightColor : Kirigami.Theme.negativeTextColor)
                                        implicitWidth: Kirigami.Units.iconSizes.smallMedium
                                        implicitHeight: Kirigami.Units.iconSizes.smallMedium
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Controls.Label { text: modelData.title + (modelData.description ? " — " + modelData.description : ""); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Controls.Label {
                                            text: modelData.category + " • " + modelData.wallet + (modelData.transfer_wallet ? " → " + modelData.transfer_wallet : "") + " • " + modelData.date_str + (modelData.tags ? " • #" + modelData.tags : "")
                                            font.pointSize: Kirigami.Theme.smallFont.pointSize
                                            opacity: 0.72
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                    Controls.Label {
                                        visible: modelData.kind !== "transfer" && modelData.classification !== "unset"
                                        text: modelData.classification === "fixed" ? qsTr("Fixed") : qsTr("Variable")
                                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                                        opacity: 0.65
                                    }
                                    Controls.Label {
                                        text: (modelData.kind === "income" ? "+ " : (modelData.kind === "expense" ? "- " : "")) + root.formatMoney(modelData.amount)
                                        font.bold: true
                                        horizontalAlignment: Text.AlignRight
                                        Layout.minimumWidth: 96
                                        color: modelData.kind === "income" ? Kirigami.Theme.positiveTextColor : (modelData.kind === "transfer" ? Kirigami.Theme.highlightColor : Kirigami.Theme.negativeTextColor)
                                    }
                                    Controls.ToolButton { icon.name: "edit-entry"; Controls.ToolTip.visible: hovered; Controls.ToolTip.text: qsTr("Edit"); onClicked: root.openEditTxDialog(modelData) }
                                    Controls.ToolButton { icon.name: "edit-delete"; Controls.ToolTip.visible: hovered; Controls.ToolTip.text: qsTr("Delete"); onClicked: backend.deleteTransaction(modelData.id) }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab2

                // ============================================================
                // ABA 2: AGENDAMENTOS
                // ============================================================
                ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    RowLayout {
                        Layout.fillWidth: true
                        Kirigami.Heading { level: 3; text: qsTr("Bills & Recurring Transactions"); Layout.fillWidth: true }
                        Controls.Button { text: qsTr("New Schedule"); icon.name: "appointment-new"; highlighted: true; onClicked: schedDialog.open() }
                    }
                    Kirigami.PlaceholderMessage {
                        Layout.fillWidth: true; Layout.fillHeight: true; visible: backend.schedules.length === 0
                        text: qsTr("No scheduled transactions")
                        explanation: qsTr("Scheduled transactions feed the cash flow forecasts and trigger due-date notifications.")
                    }
                    Controls.ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        visible: backend.schedules.length > 0
                        clip: true

                        ListView {
                            id: schedListView
                            clip: true
                            reuseItems: true
                            cacheBuffer: 160
                            spacing: Kirigami.Units.smallSpacing
                            model: backend.schedules
                            delegate: Kirigami.AbstractCard {
                                width: Math.max(100, schedListView.width - 16)
                                opacity: modelData.active ? 1.0 : 0.65
                                contentItem: RowLayout {
                                    spacing: Kirigami.Units.smallSpacing
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Controls.Label {
                                            text: !modelData.active ? qsTr("%1 [Done]").arg(modelData.title) : (modelData.overdue ? qsTr("%1 [OVERDUE]").arg(modelData.title) : modelData.title)
                                            font.bold: true
                                            font.strikeout: !modelData.active
                                            color: !modelData.active ? Kirigami.Theme.positiveTextColor : (modelData.overdue ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor)
                                            elide: Text.ElideRight; Layout.fillWidth: true
                                        }
                                        Controls.Label {
                                            text: modelData.category + " • " + modelData.wallet + (modelData.transfer_wallet ? " → " + modelData.transfer_wallet : "") + " • " + qsTr("Next: %1 (%2)").arg(modelData.next_date).arg(modelData.frequency)
                                            font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.75
                                            elide: Text.ElideRight; Layout.fillWidth: true
                                        }
                                    }
                                    Controls.Label { text: root.formatMoney(modelData.amount); font.bold: true; color: modelData.kind === "income" ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.negativeTextColor }
                                    Controls.Button {
                                        text: modelData.active ? qsTr("Complete") : qsTr("Reopen")
                                        icon.name: modelData.active ? "checkbox" : "view-refresh"
                                        flat: true
                                        Controls.ToolTip.visible: hovered
                                        Controls.ToolTip.text: modelData.active ? qsTr("Mark as done without creating a new transaction") : qsTr("Reopen scheduled transaction")
                                        onClicked: backend.toggleScheduleCompleted(modelData.id)
                                    }
                                    Controls.Button {
                                        text: qsTr("Record")
                                        icon.name: "dialog-ok-apply"
                                        enabled: modelData.active
                                        Controls.ToolTip.visible: hovered
                                        Controls.ToolTip.text: qsTr("Record the transaction now and move on to the next date")
                                        onClicked: backend.executeSchedule(modelData.id)
                                    }
                                    Controls.ToolButton { icon.name: "edit-delete"; onClicked: backend.deleteSchedule(modelData.id) }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab3

                // ============================================================
                // ABA 3: PREVISÕES
                // ============================================================
                ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    RowLayout {
                        Layout.fillWidth: true
                        Kirigami.Heading { level: 3; text: qsTr("Cash Flow Projection"); Layout.fillWidth: true }
                        Controls.ToolButton {
                            icon.name: "help-about"
                            checked: forecastTip.visible
                            Controls.ToolTip.visible: hovered
                            Controls.ToolTip.text: forecastTip.text
                            onClicked: forecastTip.visible = !forecastTip.visible
                        }
                        Controls.Label { text: qsTr("Horizon:"); font.bold: true }
                        Controls.ComboBox {
                            id: forecastCombo
                            Layout.preferredWidth: 150
                            model: [
                                { label: qsTr("%1 days").arg(30), days: 30 },
                                { label: qsTr("%1 days").arg(60), days: 60 },
                                { label: qsTr("%1 days").arg(90), days: 90 },
                                { label: qsTr("%1 days").arg(180), days: 180 },
                                { label: qsTr("%1 days").arg(365), days: 365 }
                            ]
                            textRole: "label"
                            currentIndex: {
                                var map = { "30": 0, "60": 1, "90": 2, "180": 3, "365": 4 };
                                var idx = map[String(backend.forecastDays)];
                                return idx !== undefined ? idx : 2;
                            }
                            onActivated: backend.setForecastDays(model[currentIndex].days)
                        }
                    }
                    Kirigami.InlineMessage {
                        id: forecastTip
                        Layout.fillWidth: true
                        visible: true
                        showCloseButton: true
                        type: Kirigami.MessageType.Information
                        text: qsTr("The chart shows 3 possible paths for your balance: Cautious (if you spend more than usual), Expected (if you keep your current pace + scheduled transactions) and Favorable (if you save more than average).")
                    }
                    GridLayout {
                        Layout.fillWidth: true; columns: width > 780 ? 4 : 2; columnSpacing: Kirigami.Units.mediumSpacing
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Cautious Scenario"); opacity: 0.75; font.bold: true } Kirigami.Heading { level: 3; text: root.formatMoney(backend.forecast.projected_conservative); color: Kirigami.Theme.negativeTextColor } Controls.Label { text: qsTr("If you spend more than usual"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.65 } } }
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Expected Scenario"); opacity: 0.75; font.bold: true } Kirigami.Heading { level: 3; text: root.formatMoney(backend.forecast.projected_base); color: Kirigami.Theme.highlightColor } Controls.Label { text: qsTr("Keeping the current pace"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.65 } } }
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Favorable Scenario"); opacity: 0.75; font.bold: true } Kirigami.Heading { level: 3; text: root.formatMoney(backend.forecast.projected_optimistic); color: Kirigami.Theme.positiveTextColor } Controls.Label { text: qsTr("Saving more than average"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.65 } } }
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Scheduled Impact"); opacity: 0.75; font.bold: true } Kirigami.Heading { level: 3; text: root.formatMoney(backend.forecast.scheduled_impact) } Controls.Label { text: qsTr("Bills already scheduled"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.65 } } }
                    }
                    Kirigami.AbstractCard {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        contentItem: Canvas {
                            anchors.fill: parent
                            property var pts: backend.forecast.points || []
                            onPtsChanged: requestPaint(); onWidthChanged: requestPaint(); onHeightChanged: requestPaint()
                            onPaint: {
                                var ctx = getContext("2d"); ctx.clearRect(0, 0, width, height);
                                var data = pts; if (!data || data.length < 2) return;
                                var padL = 68, padR = 24, padT = 20, padB = 28;
                                var cw = Math.max(10, width - padL - padR), ch = Math.max(10, height - padT - padB);
                                var minV = data[0].conservative, maxV = data[0].optimistic;
                                for (var i = 0; i < data.length; i++) { minV = Math.min(minV, data[i].conservative, data[i].base, data[i].optimistic); maxV = Math.max(maxV, data[i].conservative, data[i].base, data[i].optimistic); }
                                if (maxV - minV < 1) { maxV += 1; minV -= 1; }
                                function yFor(v) { return padT + ch - ((v - minV) / (maxV - minV)) * ch; }
                                function xFor(idx) { return padL + (idx / (data.length - 1)) * cw; }
                                ctx.strokeStyle = Qt.rgba(0.5, 0.5, 0.5, 0.22); ctx.fillStyle = Kirigami.Theme.textColor; ctx.font = "9px sans-serif"; ctx.textAlign = "right";
                                for (var g = 0; g <= 4; g++) { var yy = padT + (ch * g / 4); ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(width - padR, yy); ctx.stroke(); ctx.fillText(root.formatMoneyShort(maxV - (maxV - minV) * g / 4), padL - 6, yy + 3); }
                                function drawSeries(key, colorStr, lineW) { ctx.strokeStyle = colorStr; ctx.lineWidth = lineW; ctx.beginPath(); for (var k = 0; k < data.length; k++) { var x = xFor(k), y = yFor(data[k][key]); if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); } ctx.stroke(); }
                                drawSeries("conservative", Kirigami.Theme.negativeTextColor, 2); drawSeries("optimistic", Kirigami.Theme.positiveTextColor, 2); drawSeries("base", Kirigami.Theme.highlightColor, 3);
                                ctx.fillStyle = Kirigami.Theme.textColor; ctx.textAlign = "center";
                                var stepLbl = Math.max(1, Math.floor(data.length / 6));
                                for (var m = 0; m < data.length; m += stepLbl) ctx.fillText(data[m].label, xFor(m), height - 8);
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab4

                // ============================================================
                // ABA 4: INVESTIMENTOS
                // ============================================================
                ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    Kirigami.AbstractCard {
                        Layout.fillWidth: true
                        contentItem: GridLayout {
                            columns: width > 800 ? 6 : 2; columnSpacing: Kirigami.Units.smallSpacing; rowSpacing: Kirigami.Units.smallSpacing
                            ColumnLayout { Controls.Label { text: qsTr("Initial Deposit (%1)").arg(backend.currencySymbol) } MoneyField { id: invInitField; Component.onCompleted: setAmount(5000); Layout.fillWidth: true } }
                            ColumnLayout { Controls.Label { text: qsTr("Monthly Deposit (%1)").arg(backend.currencySymbol) } MoneyField { id: invMonthlyField; Component.onCompleted: setAmount(Math.max(100, Math.round(backend.behavior.avg_monthly_surplus || 500))); Layout.fillWidth: true } }
                            ColumnLayout { Controls.Label { text: qsTr("Rate (% p.a.)") } Controls.TextField { id: invRateField; text: "12.0"; Layout.fillWidth: true } }
                            ColumnLayout { Controls.Label { text: qsTr("Inflation (% p.a.)") } Controls.TextField { id: invInfField; text: "4.5"; Layout.fillWidth: true } }
                            ColumnLayout { Controls.Label { text: qsTr("Years") } Controls.SpinBox { id: invYearsSpin; from: 1; to: 50; value: 10 } }
                            Controls.Button {
                                text: qsTr("Simulate"); highlighted: true; icon.name: "office-chart-area"; Layout.alignment: Qt.AlignBottom
                                onClicked: backend.runInvestmentSim(invInitField.amountValue(), invMonthlyField.amountValue(), parseFloat(invRateField.text.replace(",", ".")) || 0, invYearsSpin.value, parseFloat(invInfField.text.replace(",", ".")) || 0)
                            }
                            Controls.ToolButton {
                                icon.name: "help-about"
                                checked: invTip.visible
                                Layout.alignment: Qt.AlignBottom
                                Controls.ToolTip.visible: hovered
                                Controls.ToolTip.text: invTip.text
                                onClicked: invTip.visible = !invTip.visible
                            }
                        }
                    }
                    Kirigami.InlineMessage {
                        id: invTip
                        Layout.fillWidth: true
                        visible: true
                        showCloseButton: true
                        type: Kirigami.MessageType.Information
                        text: qsTr("'Real Purchasing Power' already discounts the annual inflation you entered. 'Real Passive Income/Month' estimates how much you can withdraw per month without losing purchasing power.")
                    }
                    GridLayout {
                        Layout.fillWidth: true; columns: width > 780 ? 4 : 2; columnSpacing: Kirigami.Units.mediumSpacing
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Gross Wealth"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.investment.final_gross); color: Kirigami.Theme.positiveTextColor } } }
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Real Purchasing Power"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.investment.final_real); color: Kirigami.Theme.highlightColor } } }
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Accumulated Interest"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.investment.total_interest) } } }
                        Kirigami.AbstractCard { Layout.fillWidth: true; contentItem: ColumnLayout { Controls.Label { text: qsTr("Real Passive Income/Month"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.investment.passive_real_monthly); color: Kirigami.Theme.positiveTextColor } } }
                    }
                    Kirigami.AbstractCard {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        contentItem: Canvas {
                            anchors.fill: parent
                            property var pts: backend.investment.points || []
                            onPtsChanged: requestPaint(); onWidthChanged: requestPaint(); onHeightChanged: requestPaint()
                            onPaint: {
                                var ctx = getContext("2d"); ctx.clearRect(0, 0, width, height);
                                var data = pts; if (!data || data.length < 2) return;
                                var padL = 68, padR = 20, padT = 18, padB = 26;
                                var cw = Math.max(10, width - padL - padR), ch = Math.max(10, height - padT - padB);
                                var maxV = Math.max(10, data[data.length - 1].gross);
                                var barW = Math.max(6, (cw / data.length) * 0.65);
                                ctx.strokeStyle = Qt.rgba(0.5, 0.5, 0.5, 0.22); ctx.fillStyle = Kirigami.Theme.textColor; ctx.font = "9px sans-serif"; ctx.textAlign = "right";
                                for (var g = 0; g <= 4; g++) { var yy = padT + (ch * g / 4); ctx.beginPath(); ctx.moveTo(padL, yy); ctx.lineTo(width - padR, yy); ctx.stroke(); ctx.fillText(root.formatMoneyShort(maxV * (1 - g / 4)), padL - 6, yy + 3); }
                                for (var i = 0; i < data.length; i++) {
                                    var x = padL + (i / data.length) * cw;
                                    var hGross = (data[i].gross / maxV) * ch, hInv = (data[i].invested / maxV) * ch;
                                    ctx.fillStyle = Kirigami.Theme.positiveTextColor; ctx.fillRect(x, padT + ch - hGross, barW, hGross);
                                    ctx.fillStyle = Kirigami.Theme.highlightColor; ctx.fillRect(x, padT + ch - hInv, barW, hInv);
                                    ctx.fillStyle = Kirigami.Theme.textColor; ctx.textAlign = "left"; ctx.fillText(qsTr("%1y").arg(data[i].year), x + 2, height - 8);
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab5

                // ============================================================
                // ABA 5: COMPORTAMENTO, OTIMIZAÇÃO & OLLAMA IA
                // ============================================================
                Controls.ScrollView {
                    clip: true
                    contentWidth: availableWidth
                    // Largura implícita fixa: evita loop implicitWidth ↔ availableWidth dentro do Loader
                    implicitWidth: Kirigami.Units.gridUnit * 20
                    ColumnLayout {
                        width: parent.width
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.smallSpacing
                                RowLayout {
                                    Layout.fillWidth: true
                                    Kirigami.Heading { level: 3; text: qsTr("Local Financial Advisor (Ollama)"); Layout.fillWidth: true }
                                    Controls.ComboBox { id: ollamaModelCombo; model: backend.ollamaModels; Layout.preferredWidth: 210 }
                                    Controls.Button { text: qsTr("Models"); icon.name: "view-refresh"; onClicked: backend.refreshOllamaModels() }
                                    Controls.Button {
                                        text: backend.ollamaBusy ? qsTr("Analyzing...") : qsTr("Analyze with Ollama")
                                        icon.name: "system-run"; highlighted: true; enabled: !backend.ollamaBusy
                                        onClicked: { if (backend.ollamaModels.length === 0) backend.refreshOllamaModels(); backend.runOllamaAnalysis(ollamaModelCombo.currentText); }
                                    }
                                    Controls.ToolButton {
                                        icon.name: "help-about"
                                        checked: aiTip.visible
                                        Controls.ToolTip.visible: hovered
                                        Controls.ToolTip.text: aiTip.text
                                        onClicked: aiTip.visible = !aiTip.visible
                                    }
                                }
                                Kirigami.InlineMessage {
                                    id: aiTip
                                    Layout.fillWidth: true
                                    visible: true
                                    showCloseButton: true
                                    type: Kirigami.MessageType.Information
                                    text: qsTr("Use text models (e.g. llama3.2:latest or qwen2.5:3b-instruct) for quick answers. The data sent is summarized and respects your Fixed expenses.")
                                }
                                Controls.Label { Layout.fillWidth: true; visible: backend.ollamaResult.length > 0; text: backend.ollamaResult; wrapMode: Text.WordWrap }
                            }
                        }

                        GridLayout {
                            Layout.fillWidth: true; columns: width > 780 ? 4 : 2; columnSpacing: Kirigami.Units.mediumSpacing
                            Kirigami.AbstractCard { Layout.fillWidth: true; Layout.preferredWidth: 1; contentItem: ColumnLayout { Controls.Label { text: qsTr("Fixed Expenses"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.behavior.fixed_expense_total) } Controls.Label { text: qsTr("Not reducible"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.6 } } }
                            Kirigami.AbstractCard { Layout.fillWidth: true; Layout.preferredWidth: 1; contentItem: ColumnLayout { Controls.Label { text: qsTr("Variable Expenses"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.behavior.variable_expense_total) } Controls.Label { text: qsTr("Optimization focus"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.6 } } }
                            Kirigami.AbstractCard { Layout.fillWidth: true; Layout.preferredWidth: 1; contentItem: ColumnLayout { Controls.Label { text: qsTr("Unclassified Expenses"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.behavior.unclassified_expense_total) } Controls.Label { text: qsTr("Classify them in Transactions"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.6 } } }
                            Kirigami.AbstractCard { Layout.fillWidth: true; Layout.preferredWidth: 1; contentItem: ColumnLayout { Controls.Label { text: qsTr("Daily Burn Rate"); opacity: 0.7 } Kirigami.Heading { level: 3; text: root.formatMoney(backend.behavior.daily_burn) } Controls.Label { text: qsTr("Micro-spending: %1x").arg(backend.behavior.micro_count || 0); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.6 } } }
                        }

                        Kirigami.Heading {
                            level: 3
                            text: qsTr("Detected Anomalies & Suggested Fixes")
                            visible: (backend.behavior.anomalies || []).length > 0
                        }
                        Repeater {
                            model: backend.behavior.anomalies || []
                            delegate: Kirigami.AbstractCard {
                                Layout.fillWidth: true
                                contentItem: RowLayout {
                                    spacing: Kirigami.Units.mediumSpacing
                                    Kirigami.Icon { source: "data-warning"; color: Kirigami.Theme.neutralTextColor; implicitWidth: 24; implicitHeight: 24 }
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Controls.Label { text: modelData.title + " (" + modelData.category + " • " + modelData.date + ")"; font.bold: true }
                                        Controls.Label { text: modelData.suggestion; wrapMode: Text.WordWrap; Layout.fillWidth: true; opacity: 0.85 }
                                    }
                                    Controls.Label { text: root.formatMoney(modelData.amount); font.bold: true; color: Kirigami.Theme.negativeTextColor }
                                }
                            }
                        }

                        Kirigami.Heading { level: 3; text: qsTr("Optimization Tips (only expenses marked as Variable)") }
                        Kirigami.InlineMessage {
                            Layout.fillWidth: true
                            visible: (backend.behavior.optimization_tips || []).length === 0
                            type: Kirigami.MessageType.Information
                            text: qsTr("No expense was classified as 'Variable' in this period. Set the nature of your categories in Settings (or classify individual transactions).")
                            actions: [
                                Kirigami.Action {
                                    text: qsTr("Configure Categories")
                                    icon.name: "configure"
                                    onTriggered: root.currentTab = 7
                                }
                            ]
                        }
                        Repeater {
                            model: backend.behavior.optimization_tips || []
                            delegate: Kirigami.AbstractCard {
                                Layout.fillWidth: true
                                contentItem: RowLayout {
                                    Kirigami.Icon { source: "lightbulb"; implicitWidth: 24; implicitHeight: 24 }
                                    ColumnLayout { Layout.fillWidth: true; Controls.Label { text: modelData.title; font.bold: true } Controls.Label { text: modelData.detail; wrapMode: Text.WordWrap; Layout.fillWidth: true; opacity: 0.85 } }
                                    Controls.Label { text: qsTr("+ %1/month").arg(root.formatMoney(modelData.impact_monthly)); font.bold: true; color: Kirigami.Theme.positiveTextColor }
                                }
                            }
                        }

                        Kirigami.Heading { level: 3; text: qsTr("Top Categories (%1)").arg(backend.behavior.period_label || "-") }
                        Repeater {
                            model: backend.behavior.top_categories || []
                            delegate: Kirigami.AbstractCard {
                                Layout.fillWidth: true
                                contentItem: ColumnLayout {
                                    spacing: 4
                                    RowLayout { Layout.fillWidth: true; Controls.Label { text: modelData.name + " (" + modelData.count + "x)"; font.bold: true; Layout.fillWidth: true } Controls.Label { text: root.formatMoney(modelData.total) + " (" + Number(modelData.share).toLocaleString(Qt.locale(), "f", 1) + "%)" } }
                                    Controls.ProgressBar { Layout.fillWidth: true; from: 0; to: 100; value: modelData.share }
                                }
                            }
                        }

                        Kirigami.Heading { level: 3; text: qsTr("Pattern by Day of the Week") }
                        RowLayout {
                            Layout.fillWidth: true; spacing: Kirigami.Units.smallSpacing
                            Repeater {
                                model: backend.behavior.weekday_pattern || []
                                delegate: Kirigami.AbstractCard {
                                    Layout.fillWidth: true
                                    contentItem: ColumnLayout { Controls.Label { text: modelData.day; font.bold: true } Controls.Label { text: root.formatMoney(modelData.total); font.pointSize: Kirigami.Theme.smallFont.pointSize } Controls.Label { text: qsTr("%1 entries").arg(modelData.count); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.7 } }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab6

                // ============================================================
                // ABA 6: CALENDÁRIO FINANCEIRO
                // ============================================================
                ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing

                    RowLayout {
                        Layout.fillWidth: true
                        Controls.Button { icon.name: "go-previous"; onClicked: { root.selectedCalDay = 0; backend.setCalendarMonth(-1); } }
                        Kirigami.Heading { level: 2; text: backend.calendarData.label || ""; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                        Controls.Button { text: qsTr("Today"); onClicked: { root.selectedCalDay = 0; backend.resetCalendarToday(); } }
                        Controls.Button { icon.name: "go-next"; onClicked: { root.selectedCalDay = 0; backend.setCalendarMonth(1); } }
                        Controls.ToolButton {
                            icon.name: "help-about"
                            checked: calTip.visible
                            Controls.ToolTip.visible: hovered
                            Controls.ToolTip.text: calTip.text
                            onClicked: calTip.visible = !calTip.visible
                        }
                    }
                    Kirigami.InlineMessage {
                        id: calTip
                        Layout.fillWidth: true
                        visible: true
                        showCloseButton: true
                        type: Kirigami.MessageType.Information
                        text: qsTr("Spending heat map: warmer tones (amber → orange → terracotta) mark the days with the highest expenses in the month; green highlights days with a positive balance. Click a day to see the details.")
                    }

                    // Legenda do mapa de calor (paleta quente acessível para daltonismo)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        Controls.Label { text: qsTr("Spending intensity:"); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.78 }
                        RowLayout { spacing: 4; Rectangle { width: 14; height: 14; radius: 3; color: Kirigami.Theme.alternateBackgroundColor; border.color: Qt.rgba(0.5,0.5,0.5,0.3) } Controls.Label { text: qsTr("No spending"); font.pointSize: Kirigami.Theme.smallFont.pointSize } }
                        RowLayout { spacing: 4; Rectangle { width: 14; height: 14; radius: 3; color: Qt.rgba(0.98, 0.84, 0.45, 0.35) } Controls.Label { text: qsTr("Low"); font.pointSize: Kirigami.Theme.smallFont.pointSize } }
                        RowLayout { spacing: 4; Rectangle { width: 14; height: 14; radius: 3; color: Qt.rgba(0.95, 0.61, 0.07, 0.45) } Controls.Label { text: qsTr("Medium"); font.pointSize: Kirigami.Theme.smallFont.pointSize } }
                        RowLayout { spacing: 4; Rectangle { width: 14; height: 14; radius: 3; color: Qt.rgba(0.90, 0.49, 0.13, 0.60) } Controls.Label { text: qsTr("High"); font.pointSize: Kirigami.Theme.smallFont.pointSize } }
                        RowLayout { spacing: 4; Rectangle { width: 14; height: 14; radius: 3; color: Qt.rgba(0.83, 0.33, 0.00, 0.72) } Controls.Label { text: qsTr("Peak"); font.pointSize: Kirigami.Theme.smallFont.pointSize } }
                        RowLayout { spacing: 4; Rectangle { width: 14; height: 14; radius: 3; color: Qt.rgba(0.15, 0.68, 0.38, 0.32); border.color: "#27ae60"; border.width: 1 } Controls.Label { text: qsTr("Net income"); font.pointSize: Kirigami.Theme.smallFont.pointSize } }
                        Item { Layout.fillWidth: true }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Repeater {
                            model: { var loc = Qt.locale(); var names = []; for (var i = 1; i <= 7; i++) names.push(loc.dayName(i % 7, Locale.ShortFormat)); return names; }
                            delegate: Controls.Label { text: modelData; font.bold: true; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true; opacity: 0.75 }
                        }
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(410, root.height * 0.50)
                        columns: 7
                        columnSpacing: 5
                        rowSpacing: 5

                        Repeater {
                            model: backend.calendarData.cells || []
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                radius: 7
                                color: {
                                    if (modelData.day === 0) return "transparent";
                                    if (root.selectedCalDay === modelData.day) return Qt.rgba(0.24, 0.68, 0.91, 0.32);
                                    var inten = modelData.expense_intensity || 0;
                                    if (inten >= 0.75) return Qt.rgba(0.83, 0.33, 0.00, 0.55);
                                    if (inten >= 0.45) return Qt.rgba(0.90, 0.49, 0.13, 0.42);
                                    if (inten >= 0.18) return Qt.rgba(0.95, 0.61, 0.07, 0.30);
                                    if (inten > 0) return Qt.rgba(0.98, 0.84, 0.45, 0.22);
                                    if ((modelData.income || 0) > 0) return Qt.rgba(0.15, 0.68, 0.38, 0.20);
                                    return Kirigami.Theme.alternateBackgroundColor;
                                }
                                border.color: modelData.is_today ? Kirigami.Theme.highlightColor : (((modelData.income || 0) > (modelData.expense || 0) && modelData.day > 0) ? "#27ae60" : (modelData.day > 0 ? Qt.rgba(0.5, 0.5, 0.5, 0.22) : "transparent"))
                                border.width: modelData.is_today ? 2 : 1

                                MouseArea {
                                    anchors.fill: parent
                                    enabled: modelData.day > 0
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.selectedCalDay = modelData.day;
                                        root.selectedCalItems = modelData.items || [];
                                        root.selectedCalSummary = {
                                            income: modelData.income || 0,
                                            expense: modelData.expense || 0,
                                            net: modelData.net || 0,
                                            tx_count: modelData.tx_count || 0,
                                            sched_count: modelData.sched_count || 0
                                        };
                                    }
                                }

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 5
                                    spacing: 2
                                    visible: modelData.day > 0
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Controls.Label { text: String(modelData.day); font.bold: true; font.pointSize: Kirigami.Theme.smallFont.pointSize }
                                        Item { Layout.fillWidth: true }
                                        Controls.Label { visible: modelData.sched_count > 0; text: "⏰" + modelData.sched_count; font.pointSize: 8 }
                                    }
                                    Controls.Label { visible: modelData.income > 0; text: backend.privacyMode ? "+•••" : ("+" + root.formatMoneyShort(modelData.income)); color: "#1e8449"; font.bold: true; font.pointSize: 8.5; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Controls.Label { visible: modelData.expense > 0; text: backend.privacyMode ? "-•••" : ("-" + root.formatMoneyShort(modelData.expense)); color: "#922b21"; font.bold: true; font.pointSize: 8.5; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Item { Layout.fillHeight: true }
                                }
                            }
                        }
                    }

                    Kirigami.AbstractCard {
                        Layout.fillWidth: true
                        visible: root.selectedCalDay > 0
                        contentItem: RowLayout {
                            spacing: Kirigami.Units.largeSpacing
                            Controls.Label { text: qsTr("Day %1").arg(root.selectedCalDay); font.bold: true }
                            Controls.Label { text: qsTr("Income: %1").arg(root.formatMoney(root.selectedCalSummary.income)); color: Kirigami.Theme.positiveTextColor; font.bold: true }
                            Controls.Label { text: qsTr("Expenses: %1").arg(root.formatMoney(root.selectedCalSummary.expense)); color: Kirigami.Theme.negativeTextColor; font.bold: true }
                            Controls.Label { text: qsTr("Day balance: %1").arg(root.formatMoney(root.selectedCalSummary.net)); font.bold: true }
                            Item { Layout.fillWidth: true }
                            Controls.Label { text: qsTr("%1 entries • %2 scheduled").arg(root.selectedCalSummary.tx_count).arg(root.selectedCalSummary.sched_count); opacity: 0.72 }
                        }
                    }

                    Controls.Label {
                        visible: root.selectedCalDay === 0
                        text: qsTr("Click a day in the calendar to see its summary and transactions.")
                        opacity: 0.75
                    }

                    Controls.ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        ListView {
                            id: calDayList
                            clip: true
                            reuseItems: true
                            cacheBuffer: 120
                            spacing: 4
                            model: root.selectedCalItems
                            delegate: Kirigami.AbstractCard {
                                width: Math.max(100, calDayList.width - 16)
                                contentItem: RowLayout {
                                    spacing: Kirigami.Units.mediumSpacing
                                    Controls.Label { text: modelData.fixed ? qsTr("%1 [Fixed]").arg(modelData.title) : modelData.title; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Controls.Label { text: modelData.wallet + " • " + modelData.time; opacity: 0.72; font.pointSize: Kirigami.Theme.smallFont.pointSize }
                                    Controls.Label { text: root.formatMoney(modelData.amount); font.bold: true; color: modelData.kind === "income" ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.negativeTextColor }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab7

                // ============================================================
                // ABA 7: CONFIGURAÇÕES & CARTEIRAS
                // ============================================================
                Controls.ScrollView {
                    id: settingsScroll
                    clip: true
                    contentWidth: availableWidth
                    // Largura implícita fixa: evita loop implicitWidth ↔ availableWidth dentro do Loader
                    implicitWidth: Kirigami.Units.gridUnit * 20

                    ColumnLayout {
                        width: settingsScroll.availableWidth
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.Heading { level: 2; text: qsTr("Currency") }

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: Kirigami.FormLayout {
                                Controls.ComboBox {
                                    id: currencyCombo
                                    Kirigami.FormData.label: qsTr("Currency:")
                                    model: backend.currencyChoices
                                    textRole: "label"
                                    valueRole: "code"
                                    Component.onCompleted: currentIndex = Math.max(0, indexOfValue(backend.currencyCode))
                                    onActivated: backend.setCurrency(currentValue)
                                }
                                Controls.Label {
                                    Kirigami.FormData.label: qsTr("Language:")
                                    text: qsTr("Follows the system language (%1). Dates and numbers use the system format.").arg(Qt.locale().nativeLanguageName)
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                    opacity: 0.75
                                }
                            }
                        }

                        Kirigami.Heading { level: 2; text: qsTr("Backup & Sync") }

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.mediumSpacing
                                Kirigami.FormLayout {
                                    Layout.fillWidth: true
                                    Controls.CheckBox { id: autoBackupCheck; Kirigami.FormData.label: qsTr("Automatic Backup:"); text: qsTr("Save periodically in Koin format (.kbackup.json)"); checked: backend.autoBackupEnabled; onToggled: root.settingsDirty = true }
                                    RowLayout {
                                        Kirigami.FormData.label: qsTr("Frequency:")
                                        Controls.SpinBox { id: backupIntervalSpin; from: 1; to: 999; value: backend.autoBackupInterval; onValueModified: root.settingsDirty = true }
                                        Controls.ComboBox {
                                            id: backupUnitCombo
                                            model: [{ label: qsTr("Minutes"), value: "minutes" }, { label: qsTr("Hours"), value: "hours" }, { label: qsTr("Days"), value: "days" }]
                                            textRole: "label"
                                            currentIndex: backend.autoBackupUnit === "minutes" ? 0 : (backend.autoBackupUnit === "days" ? 2 : 1)
                                            onActivated: root.settingsDirty = true
                                        }
                                    }
                                    RowLayout {
                                        Kirigami.FormData.label: qsTr("Destination Folder:")
                                        Controls.TextField { id: backupDirField; Layout.fillWidth: true; text: root.pendingBackupDir; onTextEdited: { root.pendingBackupDir = text; root.settingsDirty = true; } }
                                        Controls.Button { text: qsTr("Choose..."); icon.name: "folder-open"; onClicked: backupFolderDialog.open() }
                                    }
                                    Controls.CheckBox {
                                        id: encAutoBackupCheck
                                        Kirigami.FormData.label: qsTr("Encryption:")
                                        text: qsTr("Encrypt automatic backups (.kbackup.enc)")
                                        checked: backend.encryptedAutoBackup
                                        onToggled: root.settingsDirty = true
                                    }
                                    Controls.TextField {
                                        id: encAutoBackupPassField
                                        visible: encAutoBackupCheck.checked
                                        Kirigami.FormData.label: qsTr("Backup Password:")
                                        echoMode: TextInput.Password
                                        placeholderText: backend.hasBackupPassword ? qsTr("•••••• (saved — type to change)") : qsTr("Set the password for automatic backups")
                                        onTextEdited: root.settingsDirty = true
                                    }
                                    Controls.Label { Kirigami.FormData.label: qsTr("Last Backup:"); text: backend.lastBackupStr; opacity: 0.75 }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    Controls.Button { text: qsTr("Back Up Now"); icon.name: "document-save"; onClicked: backend.runBackupNow() }
                                    Controls.Button { text: qsTr("Import Backup"); icon.name: "document-open"; onClicked: root.openFileDialog("import") }
                                    Controls.Button { text: qsTr("Export Backup"); icon.name: "document-save-as"; onClicked: root.openFileDialog("exportBackup") }
                                    Item { Layout.fillWidth: true }
                                    Controls.Button {
                                        text: root.settingsDirty ? qsTr("Save Preferences") : qsTr("Saved")
                                        highlighted: root.settingsDirty
                                        enabled: root.settingsDirty
                                        icon.name: root.settingsDirty ? "document-save" : "dialog-ok-apply"
                                        onClicked: {
                                            var units = ["minutes", "hours", "days"];
                                            backend.saveBackupSettings(autoBackupCheck.checked, backupIntervalSpin.value, units[Math.max(0, backupUnitCombo.currentIndex)], backupDirField.text, notifCheck.checked, encAutoBackupCheck.checked, encAutoBackupPassField.text);
                                            encAutoBackupPassField.text = "";
                                            root.settingsDirty = false;
                                        }
                                    }
                                }
                            }
                        }

                        Kirigami.Heading { level: 2; text: qsTr("Security & Password Lock") }

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.mediumSpacing
                                RowLayout {
                                    Layout.fillWidth: true
                                    Kirigami.Icon { source: backend.lockEnabled ? "object-locked" : "object-unlocked"; implicitWidth: 20; implicitHeight: 20 }
                                    Controls.Label {
                                        Layout.fillWidth: true
                                        text: backend.lockEnabled ? qsTr("Password lock is ON at startup and on demand.") : qsTr("Password lock is off.")
                                        font.bold: true
                                    }
                                    Controls.Button {
                                        visible: backend.lockEnabled
                                        text: qsTr("Lock Now")
                                        icon.name: "object-locked"
                                        onClicked: backend.lockNow()
                                    }
                                }
                                Kirigami.FormLayout {
                                    Layout.fillWidth: true
                                    Controls.TextField { id: secCurrentPassField; visible: backend.lockEnabled; Kirigami.FormData.label: qsTr("Current Password:"); echoMode: TextInput.Password; placeholderText: qsTr("Enter the current password to change or disable it") }
                                    Controls.TextField { id: secNewPassField; Kirigami.FormData.label: backend.lockEnabled ? qsTr("New Password:") : qsTr("Set Password:"); echoMode: TextInput.Password; placeholderText: qsTr("At least 6 characters") }
                                    Controls.TextField { id: secConfirmPassField; Kirigami.FormData.label: qsTr("Confirm Password:"); echoMode: TextInput.Password; placeholderText: qsTr("Repeat the password") }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    Controls.Button {
                                        text: backend.lockEnabled ? qsTr("Change Password") : qsTr("Enable Password Lock")
                                        icon.name: "dialog-password"
                                        highlighted: true
                                        onClicked: {
                                            if (secNewPassField.text !== secConfirmPassField.text) {
                                                root.showPassiveNotification(qsTr("The passwords do not match."), "short");
                                                return;
                                            }
                                            var ok = backend.lockEnabled
                                                ? backend.changePasswordLock(secCurrentPassField.text, secNewPassField.text)
                                                : backend.enablePasswordLock(secNewPassField.text, secRecEmailField.text);
                                            if (ok) {
                                                secCurrentPassField.text = "";
                                                secNewPassField.text = "";
                                                secConfirmPassField.text = "";
                                            }
                                        }
                                    }
                                    Controls.Button {
                                        visible: backend.lockEnabled
                                        text: qsTr("Disable Lock")
                                        icon.name: "object-unlocked"
                                        onClicked: {
                                            if (backend.disablePasswordLock(secCurrentPassField.text)) {
                                                secCurrentPassField.text = "";
                                            }
                                        }
                                    }
                                    Controls.Button {
                                        text: backend.hasResetCode ? qsTr("Regenerate Reset File (.kreset)") : qsTr("Generate Reset File (.kreset)")
                                        icon.name: "document-encrypted"
                                        onClicked: root.openFileDialog("resetSave")
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: backend.lockEnabled
                                    spacing: Kirigami.Units.mediumSpacing
                                    Controls.CheckBox {
                                        id: autoLockTrayCheck
                                        text: qsTr("Lock when minimized to the tray")
                                        checked: backend.autoLockOnTray
                                        onToggled: backend.saveAutoLockSettings(checked, backend.autoLockMinutes)
                                    }
                                    Item { Layout.fillWidth: true }
                                    Controls.Label { text: qsTr("Inactivity:") }
                                    Controls.ComboBox {
                                        id: autoLockInactivityCombo
                                        model: [
                                            { label: qsTr("Off"), mins: 0 },
                                            { label: qsTr("1 minute"), mins: 1 },
                                            { label: qsTr("%1 minutes").arg(5), mins: 5 },
                                            { label: qsTr("%1 minutes").arg(15), mins: 15 },
                                            { label: qsTr("%1 minutes").arg(30), mins: 30 }
                                        ]
                                        textRole: "label"
                                        currentIndex: {
                                            var m = backend.autoLockMinutes;
                                            if (m === 1) return 1;
                                            if (m === 5) return 2;
                                            if (m === 15) return 3;
                                            if (m === 30) return 4;
                                            return 0;
                                        }
                                        onActivated: backend.saveAutoLockSettings(backend.autoLockOnTray, model[currentIndex].mins)
                                    }
                                }
                                Kirigami.Separator { Layout.fillWidth: true }
                                Controls.Label {
                                    text: qsTr("Email Recovery (SMTP — temporary 15-minute code):")
                                    font.bold: true
                                }
                                Kirigami.FormLayout {
                                    Layout.fillWidth: true
                                    Controls.TextField { id: secRecEmailField; Kirigami.FormData.label: qsTr("Recovery Email:"); text: backend.recoveryEmail; placeholderText: "you@example.com" }
                                    RowLayout {
                                        Kirigami.FormData.label: qsTr("SMTP Server:")
                                        Layout.fillWidth: true
                                        Controls.TextField { id: secSmtpHostField; Layout.fillWidth: true; text: backend.smtpHost; placeholderText: "smtp.example.com" }
                                        Controls.SpinBox { id: secSmtpPortSpin; from: 1; to: 65535; value: backend.smtpPort }
                                        Controls.CheckBox { id: secSmtpSslCheck; text: "SSL"; checked: backend.smtpSsl }
                                    }
                                    Controls.TextField { id: secSmtpUserField; Kirigami.FormData.label: qsTr("SMTP Username:"); text: backend.smtpUser; placeholderText: "you@example.com" }
                                    Controls.TextField { id: secSmtpPassField; Kirigami.FormData.label: qsTr("Password / App Password:"); echoMode: TextInput.Password; placeholderText: qsTr("Leave blank to keep the current one") }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Item { Layout.fillWidth: true }
                                    Controls.Button {
                                        text: qsTr("Save Email Settings")
                                        icon.name: "mail-send"
                                        onClicked: {
                                            backend.saveSmtpSettings(secRecEmailField.text, secSmtpHostField.text, secSmtpPortSpin.value, secSmtpUserField.text, secSmtpPassField.text, secSmtpSslCheck.checked);
                                            secSmtpPassField.text = "";
                                        }
                                    }
                                }
                            }
                        }

                        Kirigami.Heading { level: 2; text: qsTr("Notifications & System Tray") }

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.smallSpacing
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.mediumSpacing
                                    Controls.CheckBox {
                                        id: notifCheck
                                        Layout.fillWidth: true
                                        text: qsTr("Notify about due dates and financial tips (morning, afternoon and evening)")
                                        checked: backend.notificationsEnabled
                                        onToggled: {
                                            var units = ["minutes", "hours", "days"];
                                            backend.saveBackupSettings(autoBackupCheck.checked, backupIntervalSpin.value, units[Math.max(0, backupUnitCombo.currentIndex)], backupDirField.text, notifCheck.checked);
                                        }
                                    }
                                    Controls.Button { text: qsTr("Test Now"); icon.name: "notifications"; onClicked: backend.testNotificationNow() }
                                }
                                Controls.CheckBox {
                                    id: trayCheck
                                    text: qsTr("Minimize to the system tray when closing the window")
                                    checked: backend.minimizeToTray
                                    onToggled: backend.setMinimizeToTray(checked)
                                }
                            }
                        }

                        Kirigami.Heading { level: 2; text: qsTr("Categories & Nature (Fixed / Variable)") }

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.mediumSpacing
                                Controls.Label {
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                    opacity: 0.78
                                    text: qsTr("Set the default for each category here. All transactions without a manual override automatically inherit the category's nature.")
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    Controls.TextField {
                                        id: cfgNewCatNameField
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("New category (e.g. Subscriptions, Electricity)")
                                    }
                                    Controls.ComboBox {
                                        id: cfgNewCatTypeCombo
                                        model: [qsTr("Expense"), qsTr("Income")]
                                    }
                                    Controls.ComboBox {
                                        id: cfgNewCatClsCombo
                                        model: [qsTr("Variable"), qsTr("Fixed"), qsTr("Unclassified")]
                                    }
                                    Controls.Button {
                                        text: qsTr("Create Category")
                                        icon.name: "list-add"
                                        highlighted: true
                                        onClicked: {
                                            if (cfgNewCatNameField.text.trim().length > 0) {
                                                var clsMap = ["variable", "fixed", "unset"];
                                                backend.addCategory(cfgNewCatNameField.text, cfgNewCatTypeCombo.currentIndex, "#3daee9", clsMap[cfgNewCatClsCombo.currentIndex]);
                                                cfgNewCatNameField.text = "";
                                            }
                                        }
                                    }
                                }
                                Controls.Label { text: qsTr("Expense Categories"); font.bold: true }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Repeater {
                                        model: backend.expenseCategories
                                        delegate: Controls.Button {
                                            property string clsLbl: modelData.classification === "fixed" ? qsTr("Fixed") : (modelData.classification === "variable" ? qsTr("Variable") : qsTr("Unclassified", "short label"))
                                            text: modelData.name.trim() + " • " + clsLbl
                                            highlighted: modelData.classification !== "unset"
                                            flat: modelData.classification === "unset"
                                            Controls.ToolTip.visible: hovered
                                            Controls.ToolTip.text: qsTr("Click to cycle: Unclassified → Fixed → Variable")
                                            onClicked: backend.cycleCategoryClassification(modelData.name, 0)
                                        }
                                    }
                                }
                                Controls.Label { text: qsTr("Income Categories"); font.bold: true }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Repeater {
                                        model: backend.incomeCategories
                                        delegate: Controls.Button {
                                            property string clsLbl: modelData.classification === "fixed" ? qsTr("Fixed") : (modelData.classification === "variable" ? qsTr("Variable") : qsTr("Unclassified", "short label"))
                                            text: modelData.name.trim() + " • " + clsLbl
                                            highlighted: modelData.classification !== "unset"
                                            flat: modelData.classification === "unset"
                                            Controls.ToolTip.visible: hovered
                                            Controls.ToolTip.text: qsTr("Click to cycle: Unclassified → Fixed → Variable")
                                            onClicked: backend.cycleCategoryClassification(modelData.name, 1)
                                        }
                                    }
                                }
                            }
                        }

                        Kirigami.Heading { level: 2; text: qsTr("Tags (#)") }

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.mediumSpacing
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    Controls.TextField {
                                        id: cfgNewTagField
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("New tag name (e.g. school, groceries, travel)")
                                    }
                                    Controls.Button {
                                        text: qsTr("Create Tag")
                                        icon.name: "list-add"
                                        highlighted: true
                                        onClicked: {
                                            if (cfgNewTagField.text.trim().length > 0) {
                                                backend.addTag(cfgNewTagField.text);
                                                cfgNewTagField.text = "";
                                            }
                                        }
                                    }
                                }
                                Controls.Label {
                                    visible: backend.availableTags.length === 0
                                    text: qsTr("No tags yet.")
                                    opacity: 0.7
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    Repeater {
                                        model: backend.availableTags
                                        delegate: Rectangle {
                                            width: tagRow.implicitWidth + 14
                                            height: tagRow.implicitHeight + 8
                                            radius: 12
                                            color: Kirigami.Theme.alternateBackgroundColor
                                            border.color: Qt.rgba(0.5, 0.5, 0.5, 0.3)
                                            border.width: 1
                                            RowLayout {
                                                id: tagRow
                                                anchors.centerIn: parent
                                                spacing: 4
                                                Controls.Label { text: "#" + modelData; font.bold: true }
                                                Controls.ToolButton {
                                                    icon.name: "edit-delete"
                                                    implicitWidth: 22
                                                    implicitHeight: 22
                                                    Controls.ToolTip.visible: hovered
                                                    Controls.ToolTip.text: qsTr("Delete #%1").arg(modelData)
                                                    onClicked: backend.deleteTag(modelData)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab8

                // ============================================================
                // ABA 8: CARTEIRAS (Dedicada)
                // ============================================================
                Controls.ScrollView {
                    id: walletsScroll
                    clip: true
                    contentWidth: availableWidth
                    // Largura implícita fixa: evita loop implicitWidth ↔ availableWidth dentro do Loader
                    implicitWidth: Kirigami.Units.gridUnit * 20

                    ColumnLayout {
                        width: walletsScroll.availableWidth
                        spacing: Kirigami.Units.largeSpacing

                        RowLayout {
                            Layout.fillWidth: true
                            Kirigami.Heading { level: 2; text: qsTr("Your Wallets & Accounts"); Layout.fillWidth: true }
                            Controls.Button {
                                text: qsTr("New Wallet")
                                icon.name: "list-add"
                                highlighted: true
                                onClicked: root.openWalletDialog(null)
                            }
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: width > 820 ? 2 : 1
                            columnSpacing: Kirigami.Units.mediumSpacing
                            rowSpacing: Kirigami.Units.mediumSpacing

                            Repeater {
                                model: backend.allWallets
                                delegate: Kirigami.AbstractCard {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    contentItem: ColumnLayout {
                                        spacing: Kirigami.Units.smallSpacing
                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: Kirigami.Units.smallSpacing
                                            Rectangle { width: 14; height: 28; radius: 4; color: modelData.color }
                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                spacing: 1
                                                Controls.Label { text: modelData.is_archived ? qsTr("%1 [Archived]").arg(modelData.name) : (modelData.exclude_from_reports ? qsTr("%1 [Excluded from reports]").arg(modelData.name) : (modelData.is_hidden ? qsTr("%1 [Hidden]").arg(modelData.name) : modelData.name)); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                                Controls.Label { text: qsTr("%1 • %2 transactions").arg(modelData.currency).arg(modelData.tx_count); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.7 }
                                            }
                                            Kirigami.Heading {
                                                level: 3
                                                text: root.formatMoney(modelData.balance)
                                                color: modelData.balance >= 0 ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.negativeTextColor
                                            }
                                        }
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Controls.Label { text: qsTr("Initial: %1").arg(root.formatMoney(modelData.initial_amount)); font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.72; Layout.fillWidth: true }
                                            Controls.Button {
                                                text: qsTr("View Statement")
                                                icon.name: "view-financial-account"
                                                flat: true
                                                onClicked: { backend.openWalletDetail(modelData.id); root.currentTab = 0; }
                                            }
                                            Controls.Button {
                                                text: qsTr("Edit")
                                                icon.name: "edit-entry"
                                                onClicked: root.openWalletDialog(modelData)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
    }

    Component {
        id: compTab9

                // ============================================================
                // ABA 9: ORÇAMENTOS MENSAIS
                // ============================================================
                Controls.ScrollView {
                    id: budgetsScroll
                    clip: true
                    contentWidth: availableWidth
                    // Largura implícita fixa: evita loop implicitWidth ↔ availableWidth dentro do Loader
                    implicitWidth: Kirigami.Units.gridUnit * 20

                    ColumnLayout {
                        width: budgetsScroll.availableWidth
                        spacing: Kirigami.Units.largeSpacing

                        Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            contentItem: RowLayout {
                                spacing: Kirigami.Units.smallSpacing
                                Controls.Label { text: qsTr("Category:"); font.bold: true }
                                Controls.ComboBox {
                                    id: budgetCatCombo
                                    Layout.fillWidth: true
                                    model: backend.expenseCategories
                                    textRole: "name"
                                }
                                Controls.Label { text: qsTr("Limit/Month (%1):").arg(backend.currencySymbol); font.bold: true }
                                MoneyField {
                                    id: budgetLimitField
                                    Layout.preferredWidth: 130
                                }
                                Controls.Button {
                                    text: qsTr("Set Budget")
                                    icon.name: "list-add"
                                    highlighted: true
                                    onClicked: {
                                        var cats = backend.expenseCategories;
                                        var cname = cats.length > 0 ? cats[Math.max(0, budgetCatCombo.currentIndex)].name : "";
                                        var lim = budgetLimitField.amountValue();
                                        backend.setBudget(cname, lim);
                                        budgetLimitField.setAmount("");
                                    }
                                }
                            }
                        }

                        Kirigami.PlaceholderMessage {
                            Layout.fillWidth: true
                            visible: backend.budgets.length === 0
                            text: qsTr("No monthly budgets set")
                            explanation: qsTr("Set monthly limits per category above to track your progress in the current month.")
                        }

                        Repeater {
                            model: backend.budgets
                            delegate: Kirigami.AbstractCard {
                                Layout.fillWidth: true
                                contentItem: ColumnLayout {
                                    spacing: 6
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Rectangle { width: 10; height: 18; radius: 4; color: modelData.color }
                                        Controls.Label { text: modelData.category; font.bold: true; Layout.fillWidth: true }
                                        Controls.Label {
                                            text: root.formatMoney(modelData.spent) + " / " + root.formatMoney(modelData.limit) + " (" + Number(modelData.pct).toLocaleString(Qt.locale(), "f", 1) + "%)"
                                            font.bold: true
                                            color: modelData.status === "over" ? Kirigami.Theme.negativeTextColor : (modelData.status === "warning" ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.positiveTextColor)
                                        }
                                        Controls.ToolButton {
                                            icon.name: "edit-delete"
                                            Controls.ToolTip.visible: hovered
                                            Controls.ToolTip.text: qsTr("Remove budget")
                                            onClicked: backend.deleteBudget(modelData.category)
                                        }
                                    }
                                    Controls.ProgressBar {
                                        Layout.fillWidth: true
                                        from: 0; to: 100
                                        value: modelData.bar_pct
                                    }
                                    Controls.Label {
                                        text: modelData.remaining >= 0 ? qsTr("Left this month: %1").arg(root.formatMoney(modelData.remaining)) : qsTr("Over by: %1").arg(root.formatMoney(Math.abs(modelData.remaining)))
                                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                                        opacity: 0.78
                                    }
                                }
                            }
                        }
                    }
                }
    }

    // ============================================================
    // ABA 10: COFRES (Reservas isoladas do resumo total das contas)
    // ============================================================
    Component {
        id: compTab10

        Controls.ScrollView {
            id: vaultsScroll
            clip: true
            contentWidth: availableWidth
            // Largura implícita fixa: evita loop implicitWidth ↔ availableWidth dentro do Loader
            implicitWidth: Kirigami.Units.gridUnit * 20

            ColumnLayout {
                width: vaultsScroll.availableWidth
                spacing: Kirigami.Units.largeSpacing

                Kirigami.AbstractCard {
                    Layout.fillWidth: true
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.mediumSpacing
                        Kirigami.Icon { source: "security-high"; implicitWidth: 32; implicitHeight: 32 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Controls.Label { text: qsTr("Total Saved in Vaults"); opacity: 0.75 }
                            Kirigami.Heading { level: 1; text: root.formatMoney(backend.totalVaultsBalance); color: Kirigami.Theme.positiveTextColor }
                            Controls.Label {
                                text: qsTr("These amounts are kept separate and do NOT appear in the total of your regular accounts.")
                                font.pointSize: Kirigami.Theme.smallFont.pointSize
                                opacity: 0.72
                            }
                        }
                        Controls.Button {
                            text: qsTr("New Vault")
                            icon.name: "list-add"
                            highlighted: true
                            onClicked: root.openVaultDialog(null)
                        }
                    }
                }

                Kirigami.PlaceholderMessage {
                    Layout.fillWidth: true
                    visible: backend.vaults.length === 0
                    text: qsTr("No vaults yet")
                    explanation: qsTr("Create a vault to set aside financial reserves outside the overall balance of your accounts.")
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: width > 820 ? 2 : 1
                    columnSpacing: Kirigami.Units.mediumSpacing
                    rowSpacing: Kirigami.Units.mediumSpacing

                    Repeater {
                        model: backend.vaults
                        delegate: Kirigami.AbstractCard {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            contentItem: ColumnLayout {
                                spacing: Kirigami.Units.smallSpacing
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.smallSpacing
                                    Rectangle { width: 14; height: 30; radius: 4; color: modelData.color }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        Controls.Label { text: modelData.name; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Controls.Label {
                                            visible: modelData.notes.length > 0
                                            text: modelData.notes
                                            font.pointSize: Kirigami.Theme.smallFont.pointSize
                                            opacity: 0.7
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                    Kirigami.Heading {
                                        level: 2
                                        text: root.formatMoney(modelData.balance)
                                        color: Kirigami.Theme.positiveTextColor
                                    }
                                }

                                ColumnLayout {
                                    visible: modelData.goal > 0
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Controls.ProgressBar {
                                        Layout.fillWidth: true
                                        from: 0; to: 100
                                        value: modelData.progress_pct
                                    }
                                    Controls.Label {
                                        text: qsTr("Goal: %1 (%2%)").arg(root.formatMoney(modelData.goal)).arg(Number(modelData.progress_pct).toLocaleString(Qt.locale(), "f", 1))
                                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                                        opacity: 0.75
                                    }
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Controls.Button {
                                        text: qsTr("Deposit")
                                        icon.name: "list-add"
                                        onClicked: root.openVaultMoveDialog(modelData, "deposit")
                                    }
                                    Controls.Button {
                                        text: qsTr("Withdraw")
                                        icon.name: "list-remove"
                                        enabled: modelData.balance > 0
                                        onClicked: root.openVaultMoveDialog(modelData, "withdraw")
                                    }
                                    Item { Layout.fillWidth: true }
                                    Controls.ToolButton {
                                        icon.name: "edit-entry"
                                        Controls.ToolTip.visible: hovered
                                        Controls.ToolTip.text: qsTr("Edit vault")
                                        onClicked: root.openVaultDialog(modelData)
                                    }
                                    Controls.ToolButton {
                                        icon.name: "edit-delete"
                                        Controls.ToolTip.visible: hovered
                                        Controls.ToolTip.text: qsTr("Delete vault")
                                        onClicked: backend.deleteVault(modelData.id)
                                    }
                                }

                                ColumnLayout {
                                    visible: modelData.history && modelData.history.length > 0
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Controls.Label {
                                        text: qsTr("Recent activity:")
                                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                                        font.bold: true
                                        opacity: 0.75
                                    }
                                    Repeater {
                                        model: (modelData.history || []).slice(0, 4)
                                        delegate: Controls.Label {
                                            Layout.fillWidth: true
                                            elide: Text.ElideRight
                                            font.pointSize: Kirigami.Theme.smallFont.pointSize
                                            opacity: 0.78
                                            text: (modelData.kind === "deposit" ? "+ " : "- ") + root.formatMoney(modelData.amount) +
                                                  (modelData.wallet_name ? (" (" + modelData.wallet_name + ")") : (" " + qsTr("(no account)"))) +
                                                  " • " + modelData.date_str + (modelData.note ? (" • " + modelData.note) : "")
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Criar / Editar Cofre ----------------
    ColorDialog {
        id: vaultColorPicker
        title: qsTr("Choose Vault Color")
        selectedColor: vaultDialog.selectedColor
        onAccepted: vaultDialog.selectedColor = selectedColor.toString()
    }

    Kirigami.Dialog {
        id: vaultDialog
        property string selectedColor: "#8e44ad"
        title: root.editingVaultId >= 0 ? qsTr("Edit Vault") : qsTr("New Vault")
        preferredWidth: 460
        standardButtons: Kirigami.Dialog.NoButton
        padding: Kirigami.Units.largeSpacing

        ColumnLayout {
            spacing: Kirigami.Units.mediumSpacing
            Kirigami.FormLayout {
                Layout.fillWidth: true
                Controls.TextField { id: vaultNameField; Kirigami.FormData.label: qsTr("Name:"); placeholderText: qsTr("e.g. Emergency Fund, Trip") }
                MoneyField { id: vaultInitialField; Kirigami.FormData.label: qsTr("Initial Balance (%1):").arg(backend.currencySymbol) }
                MoneyField { id: vaultGoalField; Kirigami.FormData.label: qsTr("Optional Goal (%1):").arg(backend.currencySymbol) }
                ColumnLayout {
                    Kirigami.FormData.label: qsTr("Color:")
                    Layout.fillWidth: true
                    spacing: 6
                    Flow {
                        Layout.fillWidth: true
                        spacing: 6
                        Repeater {
                            model: ["#8e44ad", "#3daee9", "#27ae60", "#f39c12", "#e74c3c", "#16a085", "#2980b9", "#d35400", "#e84393", "#607d8b"]
                            delegate: Rectangle {
                                width: 24
                                height: 24
                                radius: 12
                                color: modelData
                                border.width: vaultDialog.selectedColor.toLowerCase() === modelData.toLowerCase() ? 3 : 1
                                border.color: vaultDialog.selectedColor.toLowerCase() === modelData.toLowerCase() ? Kirigami.Theme.textColor : Qt.rgba(0.5, 0.5, 0.5, 0.4)
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: vaultDialog.selectedColor = modelData
                                }
                            }
                        }
                    }
                    RowLayout {
                        spacing: 8
                        Rectangle {
                            width: 22
                            height: 22
                            radius: 6
                            color: vaultDialog.selectedColor
                            border.color: Qt.rgba(0.5, 0.5, 0.5, 0.4)
                            border.width: 1
                        }
                        Controls.Button {
                            text: qsTr("Other Color...")
                            icon.name: "color-management"
                            flat: true
                            onClicked: vaultColorPicker.open()
                        }
                    }
                }
                Controls.TextField { id: vaultNotesField; Kirigami.FormData.label: qsTr("Note:"); placeholderText: qsTr("Purpose or details") }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: vaultDialog.close() }
                Controls.Button {
                    text: qsTr("Save")
                    highlighted: true
                    onClicked: {
                        var initAmt = vaultInitialField.amountValue();
                        var goalAmt = vaultGoalField.amountValue();
                        if (root.editingVaultId >= 0) {
                            backend.editVault(root.editingVaultId, vaultNameField.text, goalAmt, vaultDialog.selectedColor, vaultNotesField.text);
                        } else {
                            backend.addVault(vaultNameField.text, initAmt, goalAmt, vaultDialog.selectedColor, vaultNotesField.text);
                        }
                        vaultDialog.close();
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Depositar / Resgatar Cofre ----------------
    Kirigami.Dialog {
        id: vaultMoveDialog
        title: root.movingVaultKind === "deposit" ? qsTr("Deposit into: %1").arg(root.movingVaultName) : qsTr("Withdraw from: %1").arg(root.movingVaultName)
        preferredWidth: 460
        standardButtons: Kirigami.Dialog.NoButton
        padding: Kirigami.Units.largeSpacing

        ColumnLayout {
            spacing: Kirigami.Units.mediumSpacing
            Kirigami.FormLayout {
                Layout.fillWidth: true
                MoneyField { id: vaultMoveAmountField; Kirigami.FormData.label: qsTr("Amount (%1):").arg(backend.currencySymbol) }
                Controls.ComboBox {
                    id: vaultMoveWalletCombo
                    Kirigami.FormData.label: root.movingVaultKind === "deposit" ? qsTr("From (Account):") : qsTr("To (Account):")
                    model: {
                        var list = [{ id: -1, name: qsTr("No account (don't change regular accounts)") }];
                        var ws = backend.wallets || [];
                        for (var i = 0; i < ws.length; i++) list.push(ws[i]);
                        return list;
                    }
                    textRole: "name"
                }
                DateTimePickerRow {
                    id: vaultMoveDateTime
                    Kirigami.FormData.label: qsTr("Date & Time:")
                    Layout.fillWidth: true
                    onEdited: vaultMoveErrorLabel.text = ""
                }
                Controls.Label {
                    id: vaultMoveErrorLabel
                    visible: text.length > 0
                    color: Kirigami.Theme.negativeTextColor
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                }
                Controls.TextField { id: vaultMoveNoteField; Kirigami.FormData.label: qsTr("Note:"); placeholderText: qsTr("Optional") }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: vaultMoveDialog.close() }
                Controls.Button {
                    text: root.movingVaultKind === "deposit" ? qsTr("Deposit") : qsTr("Withdraw")
                    highlighted: true
                    onClicked: {
                        var amt = vaultMoveAmountField.amountValue();
                        if (isNaN(amt) || amt <= 0) {
                            vaultMoveErrorLabel.text = qsTr("Enter an amount greater than zero.");
                            return;
                        }
                        var combinedDt = vaultMoveDateTime.dateTimeStr();
                        var dtErr = backend.validateDateTime(combinedDt);
                        if (dtErr.length > 0) {
                            vaultMoveErrorLabel.text = dtErr;
                            return;
                        }
                        var m = vaultMoveWalletCombo.model;
                        var wid = (m && m.length > 0) ? m[Math.max(0, vaultMoveWalletCombo.currentIndex)].id : -1;
                        backend.moveVaultFunds(root.movingVaultId, root.movingVaultKind, amt, wid, vaultMoveNoteField.text, combinedDt);
                        vaultMoveDialog.close();
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Senha para Backup Criptografado ----------------
    Kirigami.Dialog {
        id: backupPasswordDialog
        property string mode: "import"  // "import" | "export"
        property string targetPath: ""
        title: mode === "export" ? qsTr("Encrypt Backup (.kbackup.enc)") : qsTr("Restore Encrypted Backup")
        preferredWidth: 420
        standardButtons: Kirigami.Dialog.NoButton
        padding: Kirigami.Units.largeSpacing

        ColumnLayout {
            spacing: Kirigami.Units.mediumSpacing
            Controls.Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: backupPasswordDialog.mode === "export"
                    ? qsTr("Set a strong password (AES-256-GCM) to protect this backup:")
                    : qsTr("This backup is encrypted. Enter the password to restore it:")
            }
            Kirigami.FormLayout {
                Layout.fillWidth: true
                Controls.TextField { id: backupPwdField; Kirigami.FormData.label: qsTr("Password:"); echoMode: TextInput.Password; placeholderText: qsTr("Backup password") }
                Controls.TextField { id: backupPwdConfirmField; visible: backupPasswordDialog.mode === "export"; Kirigami.FormData.label: qsTr("Confirm:"); echoMode: TextInput.Password; placeholderText: qsTr("Repeat the password") }
            }
            Controls.Label {
                id: backupPwdErrorLabel
                visible: text.length > 0
                color: Kirigami.Theme.negativeTextColor
                font.pointSize: Kirigami.Theme.smallFont.pointSize
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: backupPasswordDialog.close() }
                Controls.Button {
                    text: backupPasswordDialog.mode === "export" ? qsTr("Export Encrypted") : qsTr("Decrypt & Import")
                    highlighted: true
                    onClicked: {
                        if (backupPwdField.text.length === 0) {
                            backupPwdErrorLabel.text = qsTr("Enter the password.");
                            return;
                        }
                        if (backupPasswordDialog.mode === "export") {
                            if (backupPwdField.text !== backupPwdConfirmField.text) {
                                backupPwdErrorLabel.text = qsTr("The passwords do not match.");
                                return;
                            }
                            if (backend.exportEncryptedBackupFile(backupPasswordDialog.targetPath, backupPwdField.text)) {
                                backupPasswordDialog.close();
                            }
                        } else {
                            if (backend.importEncryptedBackupFile(backupPasswordDialog.targetPath, backupPwdField.text)) {
                                backupPasswordDialog.close();
                            } else {
                                backupPwdErrorLabel.text = qsTr("Wrong password or corrupted file.");
                            }
                        }
                    }
                }
            }
        }
    }

    // ---------------- Diálogo: Código de Reset Gerado ----------------
    Kirigami.Dialog {
        id: resetCodeResultDialog
        title: qsTr("Reset File Generated")
        preferredWidth: 440
        standardButtons: Kirigami.Dialog.Ok
        padding: Kirigami.Units.largeSpacing

        ColumnLayout {
            spacing: Kirigami.Units.mediumSpacing
            Controls.Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("Keep the .kreset file and the code below in a safe place. Only the cryptographic hash was saved in the settings:")
            }
            Controls.TextField {
                id: resetCodeDisplayLabel
                Layout.fillWidth: true
                readOnly: true
                font.bold: true
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }

    // ---------------- Diálogo: Recuperação de Senha ----------------
    Kirigami.Dialog {
        id: recoveryDialog
        title: qsTr("Recover Access to Koin")
        preferredWidth: 480
        standardButtons: Kirigami.Dialog.NoButton
        padding: Kirigami.Units.largeSpacing

        ColumnLayout {
            spacing: Kirigami.Units.mediumSpacing
            Controls.TabBar {
                id: recTabBar
                Layout.fillWidth: true
                Controls.TabButton { text: qsTr("Reset File / Code") }
                Controls.TabButton { text: qsTr("Code by Email") }
            }

            ColumnLayout {
                visible: recTabBar.currentIndex === 0
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                RowLayout {
                    Layout.fillWidth: true
                    Controls.TextField { id: recCodeField; Layout.fillWidth: true; placeholderText: "KOIN-XXXX-XXXX-XXXX-XXXX" }
                    Controls.Button { text: qsTr("Open .kreset"); icon.name: "document-open"; onClicked: root.openFileDialog("resetLoad") }
                }
            }

            ColumnLayout {
                visible: recTabBar.currentIndex === 1
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                RowLayout {
                    Layout.fillWidth: true
                    Controls.Label { Layout.fillWidth: true; text: backend.recoveryEmail ? qsTr("Send to: %1").arg(backend.recoveryEmail) : qsTr("Email/SMTP not configured"); opacity: 0.8 }
                    Controls.Button { text: qsTr("Send Code"); icon.name: "mail-send"; onClicked: backend.requestEmailRecoveryCode() }
                }
                Controls.Label {
                    id: recEmailStatusLabel
                    visible: text.length > 0
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                }
                Controls.TextField { id: recOtpField; Layout.fillWidth: true; placeholderText: qsTr("6-digit code received by email") }
            }

            Kirigami.FormLayout {
                Layout.fillWidth: true
                Controls.TextField { id: recNewPassField; Kirigami.FormData.label: qsTr("New Password:"); echoMode: TextInput.Password; placeholderText: qsTr("At least 6 characters") }
                Controls.TextField { id: recConfirmPassField; Kirigami.FormData.label: qsTr("Confirm:"); echoMode: TextInput.Password; placeholderText: qsTr("Repeat the new password") }
            }

            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Controls.Button { text: qsTr("Cancel"); onClicked: recoveryDialog.close() }
                Controls.Button {
                    text: qsTr("Reset Password")
                    highlighted: true
                    onClicked: {
                        if (recNewPassField.text !== recConfirmPassField.text) {
                            root.showPassiveNotification(qsTr("The passwords do not match."), "short");
                            return;
                        }
                        var ok = recTabBar.currentIndex === 0
                            ? backend.recoverWithResetCode(recCodeField.text, recNewPassField.text)
                            : backend.recoverWithEmailOtp(recOtpField.text, recNewPassField.text);
                        if (ok) {
                            recCodeField.text = "";
                            recOtpField.text = "";
                            recNewPassField.text = "";
                            recConfirmPassField.text = "";
                            recoveryDialog.close();
                        }
                    }
                }
            }
        }
    }

    // ---------------- Tela de Bloqueio (Lock Screen Overlay) ----------------
    Rectangle {
        id: lockOverlay
        anchors.fill: parent
        z: 9999
        visible: backend.isLocked
        color: Kirigami.Theme.backgroundColor

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
        }

        Kirigami.AbstractCard {
            anchors.centerIn: parent
            width: Math.min(parent.width - 48, 420)
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.mediumSpacing
                Kirigami.Icon {
                    source: "object-locked"
                    Layout.alignment: Qt.AlignHCenter
                    implicitWidth: 48
                    implicitHeight: 48
                }
                Kirigami.Heading {
                    level: 2
                    text: qsTr("Koin Locked")
                    Layout.alignment: Qt.AlignHCenter
                }
                Controls.Label {
                    text: qsTr("Enter your password to access your finances.")
                    Layout.alignment: Qt.AlignHCenter
                    opacity: 0.78
                }
                Controls.TextField {
                    id: lockPassField
                    Layout.fillWidth: true
                    echoMode: TextInput.Password
                    placeholderText: qsTr("Access password")
                    onAccepted: {
                        if (backend.unlockWithPassword(lockPassField.text)) {
                            lockPassField.text = "";
                            lockErrorLabel.text = "";
                        } else {
                            lockErrorLabel.text = qsTr("Wrong password.");
                        }
                    }
                }
                Controls.Label {
                    id: lockErrorLabel
                    visible: text.length > 0
                    color: Kirigami.Theme.negativeTextColor
                    Layout.alignment: Qt.AlignHCenter
                }
                RowLayout {
                    Layout.fillWidth: true
                    Controls.Button {
                        text: qsTr("Forgot Password")
                        flat: true
                        onClicked: recoveryDialog.open()
                    }
                    Item { Layout.fillWidth: true }
                    Controls.Button {
                        text: qsTr("Unlock")
                        icon.name: "object-unlocked"
                        highlighted: true
                        onClicked: {
                            if (backend.unlockWithPassword(lockPassField.text)) {
                                lockPassField.text = "";
                                lockErrorLabel.text = "";
                            } else {
                                lockErrorLabel.text = qsTr("Wrong password.");
                            }
                        }
                    }
                }
            }
        }
    }
}

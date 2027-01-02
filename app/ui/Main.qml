// Retro Switch's window: a sidebar of pages (home, 3DS games, older consoles, the console, what's needed, settings), the job under way
// and its log at the bottom. Everything it does goes through `app` (retro_switch.py's Bridge).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ApplicationWindow {
    id: win
    width: 1280
    height: 800
    minimumWidth: 1000
    minimumHeight: 640
    visible: true
    title: app.tr("Retro Switch", app.lang)
    color: c.bg

    QtObject {
        id: c
        readonly property color bg: "#121419"
        readonly property color side: "#181B22"
        readonly property color card: "#1F232C"
        readonly property color card2: "#272C37"
        readonly property color line: "#2F3542"
        readonly property color text: "#F2F4F8"
        readonly property color dim: "#9AA3B2"
        readonly property color accent: "#00C3E3"
        readonly property color missing: "#FF2BD6"   // (a homebrew not on the card: flashy pink)
        readonly property color update: "#C6FF00"    // (a newer release on GitHub: flashy lime)
        readonly property color red: "#E60012"
        readonly property color ok: "#3DDC84"
        readonly property color warn: "#FFC400"
    }

    property string page: startPage
    property string retroSys: startSys || "gb"
    property var curSys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
    // a port besides Twilight Princess (ports.py): its own card in place of the library's sections
    // a homebrew's state (updates.py): "missing", "update", or ""
    function alertOf(id) { var st = app.progState[id]; return st ? st.state : "" }
    function sysAlert(sys) {
        if (!sys) return ""
        var ids = (sys.app ? [sys.app] : []).concat((sys.alts || []).map(a => a.id))
        var a = ids.map(alertOf)
        return a.indexOf("missing") >= 0 && sys.app && alertOf(sys.app) === "missing" ? "missing" : a.indexOf("update") >= 0 ? "update" : ""
    }
    function verb(id, name) {
        var st = app.progState[id]
        return st && st.state === "update" ? app.tr("Mettre à jour ", app.lang) + name + (st.latest ? " (" + (st.have ? st.have + " → " : "") + st.latest + ")" : "")
                                           : app.tr("Installer ", app.lang) + name
    }
    property var curPort: { for (var i = 0; i < app.ports.length; i++) if (app.ports[i].id === retroSys) return app.ports[i]; return null }
    // the games ticked on the console page, to send only them (cleared with another console)
    property var picked: ({})
    property int pickedCount: 0
    onRetroSysChanged: { picked = ({}); pickedCount = 0 }
    function togglePick(file) {
        var p = ({})
        for (var k in picked) if (k !== file) p[k] = true
        if (!picked[file]) p[file] = true
        picked = p
        pickedCount = Object.keys(p).length
    }
    function pickWhere(roms, test) {
        var p = ({})
        for (var i = 0; i < roms.length; i++) if (test(roms[i])) p[roms[i].file] = true
        picked = p
        pickedCount = Object.keys(p).length
    }
    property string selectedGame: startGame
    property bool logOpen: false

    // ---------------------------------------------------------------- small parts
    component Btn: Button {
        id: b
        property color tone: c.card2
        property bool primary: false
        property string alert: ""   // "missing" or "update": the homebrew it installs isn't on the card, or has a newer release
        readonly property bool flashy: alert === "missing" || alert === "update"
        font.weight: flashy ? Font.DemiBold : Font.Normal
        implicitHeight: 40
        leftPadding: 18
        rightPadding: 18
        font.pixelSize: 14
        contentItem: Text {
            text: b.text
            font: b.font
            color: b.enabled ? (b.primary || b.flashy ? "#0B0D10" : c.text) : c.dim
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 20
            readonly property color flash: b.alert === "missing" ? c.missing : c.update
            color: !b.enabled ? c.card : b.flashy ? (b.down ? Qt.darker(flash, 1.2) : b.hovered ? Qt.lighter(flash, 1.15) : flash)
                   : b.primary ? (b.down ? Qt.darker(c.accent, 1.2) : b.hovered ? Qt.lighter(c.accent, 1.1) : c.accent)
                               : (b.down ? Qt.darker(b.tone, 1.2) : b.hovered ? Qt.lighter(b.tone, 1.25) : b.tone)
            border.color: b.primary || b.flashy ? "transparent" : c.line
            Rectangle {  // (its glow, breathing)
                visible: b.flashy && b.enabled
                anchors.fill: parent; anchors.margins: -4
                radius: 24; color: "transparent"; border.width: 3; border.color: parent.flash
                SequentialAnimation on opacity {
                    running: b.flashy && b.enabled; loops: Animation.Infinite
                    NumberAnimation { from: 0.85; to: 0.1; duration: 700; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.1; to: 0.85; duration: 700; easing.type: Easing.InOutSine }
                }
            }
        }
    }

    component Card: Rectangle {
        color: c.card
        radius: 16
        border.color: c.line
    }

    // a part of a page, set apart: its own tint, a stripe of its colour on the left, its title above
    component Section: Rectangle {
        id: sec
        property string title
        property color tone: c.accent
        default property alias content: secInner.data
        Layout.fillWidth: true
        Layout.leftMargin: 36
        Layout.rightMargin: 36
        implicitHeight: secInner.y + secInner.implicitHeight + 16
        radius: 14
        color: Qt.rgba(tone.r, tone.g, tone.b, 0.07)
        border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.32)
        Rectangle { x: 10; y: 12; width: 4; height: parent.height - 24; radius: 2; color: sec.tone }
        Text { id: secTitle; x: 28; y: 12; text: sec.title; color: sec.tone; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 1.2 }
        ColumnLayout { id: secInner; x: 28; y: secTitle.y + secTitle.height + 10; width: parent.width - 28 - 16; spacing: 10 }
    }

    component Heading: Text {
        color: c.text
        font.pixelSize: 26
        font.weight: Font.DemiBold
    }

    component Dim: Text {
        color: c.dim
        font.pixelSize: 14
        wrapMode: Text.WordWrap
    }

    component Pill: Rectangle {
        id: p
        property string label
        property bool on: false
        property string alert: ""   // (its homebrew isn't on the card, or has a newer release: a flashy dot)
        property color tone: c.accent
        readonly property bool hovered: ma.containsMouse
        signal clicked
        implicitHeight: 36
        implicitWidth: pt.implicitWidth + 32
        radius: 18
        color: on ? tone : (ma.containsMouse ? c.card2 : c.card)
        border.color: on ? Qt.lighter(tone, 1.3) : c.line
        Text {
            id: pt
            anchors.centerIn: parent
            text: p.label
            color: c.text
            font.pixelSize: 14
            font.weight: p.on ? Font.DemiBold : Font.Normal
        }
        Rectangle {
            visible: p.alert === "missing" || p.alert === "update"
            width: 12; height: 12; radius: 6
            anchors.right: parent.right; anchors.top: parent.top; anchors.rightMargin: -2; anchors.topMargin: -2
            color: p.alert === "missing" ? c.missing : c.update
            border.color: c.bg; border.width: 2
        }
        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: p.clicked()
        }
    }

    component Toggle: Row {
        id: tg
        property string label
        property bool on: false
        signal clicked
        spacing: 12
        Rectangle {
            width: 44; height: 24; radius: 12
            color: tg.on ? c.accent : c.card2
            border.color: c.line
            Rectangle { width: 18; height: 18; radius: 9; y: 3; x: tg.on ? 23 : 3; color: "white"; Behavior on x { NumberAnimation { duration: 120 } } }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: tg.clicked() }
        }
        Text { text: tg.label; color: c.text; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
    }

    component Field: ColumnLayout {
        id: f
        property string label
        property string key
        property bool folder: true
        property bool secret: false
        property string hint: ""
        spacing: 6
        Layout.fillWidth: true
        Text { text: f.label; color: c.dim; font.pixelSize: 13 }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            TextField {
                id: tf
                Layout.fillWidth: true
                text: app.settings[f.key] !== undefined ? String(app.settings[f.key]) : ""
                color: c.text
                font.pixelSize: 14
                placeholderText: f.hint
                placeholderTextColor: c.dim
                echoMode: f.secret ? TextInput.Password : TextInput.Normal
                background: Rectangle { radius: 10; color: c.bg; border.color: tf.activeFocus ? c.accent : c.line }
                onEditingFinished: app.set(f.key, text)
            }
            Btn {
                visible: f.folder
                text: app.tr("Choisir…", app.lang)
                onClicked: { folderDlg.key = f.key; folderDlg.open() }
            }
        }
    }

    FolderDialog {
        id: folderDlg
        property string key
        onAccepted: app.set(key, selectedFolder)
    }
    FileDialog {
        id: dumpDlg
        title: app.tr("Des jeux 3DS (dumps)", app.lang)
        fileMode: FileDialog.OpenFiles
        nameFilters: [app.tr("Jeux 3DS (*.3ds *.cci *.cia *.cxi *.app)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: { var k = app.addDumps(selectedFiles); if (k) selectedGame = k; page = "games" }
    }
    FileDialog {
        id: modFileDlg
        title: app.tr("Des mods (fichiers)", app.lang)
        fileMode: FileDialog.OpenFiles
        nameFilters: [app.tr("Mods (*.zip *.7z *.ips *.bps *.bin)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: app.addMods(selectedGame, selectedFiles)
    }
    FolderDialog {
        id: modDirDlg
        title: app.tr("Un mod (dossier : romfs/, code.ips, textures...)", app.lang)
        onAccepted: app.addMods(selectedGame, [selectedFolder])
    }
    FileDialog {
        id: romDlg
        title: app.tr("Des ROM", app.lang)
        fileMode: FileDialog.OpenFiles
        onAccepted: app.addRoms(retroSys, selectedFiles)
    }
    FolderDialog { id: themeDirDlg; title: app.tr("Le dossier d'un thème Recalbox (celui avec theme.xml)", app.lang); onAccepted: app.importTheme(selectedFolder) }
    FileDialog {
        id: themeZipDlg
        title: app.tr("Un thème Recalbox en .zip", app.lang)
        nameFilters: [app.tr("Archive zip (*.zip)", app.lang)]
        onAccepted: app.importTheme(selectedFile)
    }
    FileDialog {
        id: consolePicDlg
        property string target: retroSys  // (the Switch's dumps: the Switch's tab or the Switch 2's)
        title: app.tr("Une image pour la console (dans le menu de la Switch)", app.lang)
        nameFilters: [app.tr("Images (*.png *.jpg *.jpeg *.webp)", app.lang)]
        onAccepted: app.setConsolePicture(target, selectedFile)
    }
    FileDialog {
        id: bgDlg
        property string target
        title: app.tr("Un fond d'écran pour cet onglet du menu (1280×720, recadré)", app.lang)
        nameFilters: [app.tr("Images (*.png *.jpg *.jpeg *.webp)", app.lang)]
        onAccepted: app.setBackground(target, selectedFile)
    }
    FileDialog {
        id: colPicDlg
        property string target
        title: app.tr("Une image pour la collection (dans le menu de la Switch)", app.lang)
        nameFilters: [app.tr("Images (*.png *.jpg *.jpeg *.webp)", app.lang)]
        onAccepted: app.setCollectionPicture(target, selectedFile)
    }
    FileDialog {
        id: musicDlg
        title: app.tr("Des musiques pour le menu (MP3, OGG, WAV)", app.lang)
        fileMode: FileDialog.OpenFiles
        nameFilters: [app.tr("Musiques (*.mp3 *.ogg *.wav)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: app.addMusic(musicCol.target, selectedFiles)
    }
    FileDialog {
        id: portFileDlg
        title: curPort ? app.tr("Ton jeu pour ", app.lang) + curPort.program + " : " + curPort.needs : ""
        nameFilters: curPort && curPort.exts.length ? [curPort.game + " (" + curPort.exts.map(e => "*" + e).join(" ") + ")"] : []
        onAccepted: app.addPortGame(retroSys, selectedFile)
    }
    FileDialog {
        id: portImgDlg
        title: curPort ? app.tr("L'image de ", app.lang) + curPort.game + app.tr(" dans le menu (onglet Portages)", app.lang) : ""
        nameFilters: [app.tr("Images", app.lang) + " (*.png *.jpg *.jpeg *.webp)"]
        onAccepted: { app.setPortImage(retroSys, selectedFile); logOpen = true }
    }
    FileDialog { id: tfRomDlg; title: app.tr("Ta ROM NES pour les mods de Triforge", app.lang); nameFilters: [app.tr("ROM NES (*.nes)", app.lang)]; onAccepted: app.sendTfRom(selectedFile) }
    FolderDialog { id: portDirDlg; title: curPort ? app.tr("Le dossier de ton jeu pour ", app.lang) + curPort.program + " : " + curPort.needs : ""; onAccepted: app.addPortGame(retroSys, selectedFolder) }
    FolderDialog { id: mugenDirDlg; title: app.tr("Un pack M.U.G.E.N (son dossier : chars/, stages/…, ou un personnage)", app.lang); onAccepted: app.addMugenPack(selectedFolder) }
    FileDialog {
        id: mugenZipDlg
        title: app.tr("Un pack M.U.G.E.N en .zip", app.lang)
        nameFilters: [app.tr("Pack (*.zip)", app.lang)]
        onAccepted: app.addMugenPack(selectedFile)
    }
    FileDialog {
        id: nroDlg
        title: app.tr("Le .nro de l'émulateur", app.lang)
        nameFilters: [app.tr("Programme Switch (*.nro)", app.lang)]
        // (which one: the console's own program, else its first emulator of its own)
        onAccepted: {
            var sys = null
            for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) sys = app.systems[i]
            if (!sys) return
            var name = String(selectedFile).toLowerCase()
            var id = sys.app
            for (var k = 0; k < sys.alts.length; k++) if (name.indexOf(sys.alts[k].id.slice(0, 4)) >= 0 || !id) id = sys.alts[k].id
            app.installAppFile(id, selectedFile); logOpen = true
        }
    }
    FileDialog {
        id: gametdbDlg
        title: app.tr("La base de GameTDB (switchtdb.zip, téléchargé sur www.gametdb.com)", app.lang)
        nameFilters: [app.tr("Base GameTDB (*.zip *.xml)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: app.importGameTdb(selectedFile)
    }
    FileDialog {
        id: coverFileDlg
        title: app.tr("Une image pour la jaquette", app.lang)
        nameFilters: [app.tr("Images (*.png *.jpg *.jpeg)", app.lang)]
        onAccepted: { app.coverFromFile(retroSys, coverPop.rom.file, selectedFile); coverPop.close() }
    }
    // a game deleted: from the library and from the console's card (its saves stay), after a yes
    Popup {
        id: removePop
        property var rom: ({})
        function openFor(r) { rom = r; open() }
        anchors.centerIn: Overlay.overlay
        width: 560
        modal: true
        padding: 22
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            width: parent.width
            spacing: 12
            Text { text: app.tr("Supprimer « ", app.lang) + (removePop.rom.title || "") + " » ?"; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 13
                text: (removePop.rom.onCard === "only" ? app.tr("Il est retiré de la carte de la console (il n'est pas sur ce PC).", app.lang)
                                                       : app.tr("Il est retiré de la bibliothèque de ce PC, et de la carte de la console (tout de suite si elle est branchée, sinon la prochaine fois).", app.lang))
                      + app.tr(" Ses jaquettes et images partent avec lui ; ses sauvegardes restent. On ne peut pas le récupérer ensuite.", app.lang)
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Annuler", app.lang); onClicked: removePop.close() }
                Btn { primary: true; text: app.tr("Supprimer", app.lang); onClicked: { app.removeRom(retroSys, removePop.rom.file); removePop.close() } }
            }
        }
    }
    // a Switch game's mods (switch_mods.py): kept on the PC as on the card, sent to NX2 BreRun's folder for the game, turned on there
    FileDialog {
        id: swModFileDlg
        title: app.tr("Un mod pour ce jeu (.zip, .7z, .rar, ou un patch .ips / .pchtxt)", app.lang)
        nameFilters: [app.tr("Mods (*.zip *.7z *.rar *.ips *.ips32 *.pchtxt)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: app.addSwitchMod(swModPop.file, selectedFile)
    }
    FolderDialog { id: swModDirDlg; title: app.tr("Le dossier du mod (déjà décompressé)", app.lang); onAccepted: app.addSwitchMod(swModPop.file, selectedFolder) }
    Popup {
        id: swModPop
        property string file: ""
        property string title: ""
        property var info: ({})
        property string tidError: ""
        function openFor(r) { file = r.file; title = r.title; tidError = ""; reload(); tidField.text = info.tid || ""; open() }
        function reload() { info = app.switchMods(file) }
        Connections { target: app; function onSwitchModsChanged() { if (swModPop.visible) swModPop.reload() } }
        anchors.centerIn: Overlay.overlay
        width: 780; height: 620
        modal: true
        padding: 22
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 10
            Text { text: app.tr("Mods de « ", app.lang) + swModPop.title + " »"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 12
                text: swModPop.info.tid
                      ? app.tr("Title id ", app.lang) + swModPop.info.tid + " · " + swModPop.info.brerun + app.tr(" · sur la console : ", app.lang) + swModPop.info.folder + "/"
                      : app.tr("Le nom du dump ne dit pas son title id : mets celui que BreRun affiche pour ce jeu (Y sur le jeu), 16 caractères comme 0100152000022000.", app.lang)
            }
            RowLayout {
                visible: !swModPop.info.tid || swModPop.info.typed
                spacing: 8
                TextField {
                    id: tidField
                    Layout.preferredWidth: 240
                    color: c.text; font.pixelSize: 14; font.family: "monospace"
                    placeholderText: "0100…000"
                    background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                    onAccepted: { swModPop.tidError = app.setSwitchTid(swModPop.file, text) }
                }
                Btn { text: app.tr("Garder ce title id", app.lang); onClicked: swModPop.tidError = app.setSwitchTid(swModPop.file, tidField.text) }
                Dim { visible: !!swModPop.tidError; color: c.warn; font.pixelSize: 12; Layout.fillWidth: true; text: swModPop.tidError }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                enabled: !!swModPop.info.tid
                Btn { primary: true; text: app.tr("Ajouter un mod (.zip, .7z, .rar, .ips)…", app.lang); onClicked: swModFileDlg.open() }
                Btn { text: app.tr("Ajouter un dossier…", app.lang); onClicked: swModDirDlg.open() }
                Btn { text: app.tr("Renvoyer sur la console", app.lang); enabled: (swModPop.info.mods || []).length > 0; onClicked: app.sendSwitchMods(swModPop.file) }
                Btn { text: app.tr("Dossier sur ce PC", app.lang); onClicked: app.openSwitchMods(swModPop.file) }
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: swModPop.info.mods || []
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view.width; height: 58; radius: 10
                    color: c.card; border.color: c.line
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 10
                        spacing: 8
                        Text { text: (index + 1) + "."; color: c.dim; font.pixelSize: 13 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: modelData.name; color: c.text; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                            Dim {
                                font.pixelSize: 11; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                text: modelData.kind === "romfs" ? app.tr("Pack RomFS · ", app.lang) + modelData.files + app.tr(" fichiers · ", app.lang) + modelData.size
                                                                 : app.tr("Patchs de code (.ips) · ", app.lang) + modelData.files + app.tr(" fichier(s) · à allumer dans BreRun en mode Direct", app.lang)
                            }
                        }
                        Pill {
                            visible: modelData.kind === "romfs"
                            label: modelData.on ? app.tr("Allumé", app.lang) : app.tr("Éteint", app.lang); on: modelData.on
                            onClicked: app.setSwitchModOn(swModPop.file, modelData.name, !modelData.on)
                        }
                        Btn { text: "↑"; implicitHeight: 34; leftPadding: 12; rightPadding: 12; enabled: index > 0; onClicked: app.moveSwitchMod(swModPop.file, modelData.name, -1) }
                        Btn { text: "↓"; implicitHeight: 34; leftPadding: 12; rightPadding: 12; enabled: index < (swModPop.info.mods || []).length - 1; onClicked: app.moveSwitchMod(swModPop.file, modelData.name, 1) }
                        Btn { text: app.tr("Retirer", app.lang); implicitHeight: 34; onClicked: app.removeSwitchMod(swModPop.file, modelData.name) }
                    }
                }
                Dim { anchors.centerIn: parent; width: parent.width - 40; horizontalAlignment: Text.AlignHCenter; visible: (swModPop.info.mods || []).length === 0
                      text: app.tr("Pas encore de mod pour ce jeu. Un mod de GameBanana ou d'ailleurs (son .zip, tel quel) : l'app trouve son romfs/, le range comme BreRun le veut et l'allume.", app.lang) }
            }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 12
                text: app.tr("Chaque changement part tout de suite sur la console (USB ou FTP). Les packs allumés le sont aussi dans BreRun (Y sur le jeu → Mods) ; le dernier de la liste gagne quand deux changent le même fichier. Prends un mod fait pour ta version du jeu.", app.lang)
            }
            RowLayout { Item { Layout.fillWidth: true } Btn { text: app.tr("Fermer", app.lang); onClicked: swModPop.close() } }
        }
    }
    // the Switch 2 games' cheat codes (switch_cheats.py): read from the console, changed here, put back; made on the console by NX2
    // BreRun (triches), in its in-game menu
    Popup {
        id: cheatPop
        objectName: "cheatPop"
        property var games: []
        property int gi: 0
        property int bi: 0
        property var codes: []
        property string err: ""
        property int openLines: -1
        readonly property var game: games.length > gi ? games[gi] : null
        readonly property string tid: game ? game.tid : ""
        readonly property string build: game && game.builds.length > bi ? game.builds[bi] : ""
        function openIt() { err = ""; openLines = -1; reload(); open() }
        function reload() {
            games = app.cheatGames()
            if (gi >= games.length) gi = 0
            if (!game || bi >= game.builds.length) bi = 0
            codes = tid && build ? app.cheatCodes(tid, build) : []
        }
        function said(e) { err = e; if (!e) openLines = -1 }
        Connections { target: app; function onCheatsChanged() { if (cheatPop.visible) cheatPop.reload() } }
        anchors.centerIn: Overlay.overlay
        width: 880; height: 680
        modal: true
        padding: 22
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 10
            Text { text: app.tr("Codes de triche des jeux Switch 2", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 12
                text: app.tr("Ceux de NX2 BreRun (triches) : faits en jeu (+ et − ensemble → Triches → Chercher en mémoire), gardés sur la console dans /switch/nx2-brerun/contents/(title id du jeu)/cheats/. Lis-les, renomme-les, change leur valeur ou leurs lignes, supprime-les, puis « Mettre à jour sur la Switch 2 » : pris au prochain lancement du jeu.", app.lang)
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Btn { primary: cheatPop.games.length === 0; text: app.tr("Lire depuis la console", app.lang); onClicked: { cheatPop.err = ""; app.readCheats(); logOpen = true } }
                ComboBox {
                    Layout.fillWidth: true
                    visible: cheatPop.games.length > 0
                    model: cheatPop.games.map(function(g) { return (g.title ? g.title + "  ·  " : "") + g.tid + (g.changed ? app.tr("  ·  changé, pas encore sur la console", app.lang) : "") })
                    currentIndex: cheatPop.gi
                    onActivated: { cheatPop.gi = currentIndex; cheatPop.bi = 0; cheatPop.openLines = -1; cheatPop.reload() }
                }
                ComboBox {
                    Layout.preferredWidth: 220
                    visible: !!cheatPop.game && cheatPop.game.builds.length > 1
                    model: cheatPop.game ? cheatPop.game.builds.map(function(b) { return app.tr("Version ", app.lang) + b }) : []
                    currentIndex: cheatPop.bi
                    onActivated: { cheatPop.bi = currentIndex; cheatPop.openLines = -1; cheatPop.reload() }
                }
                Btn {
                    visible: !!cheatPop.game
                    primary: !!cheatPop.game && cheatPop.game.changed
                    text: app.tr("Mettre à jour sur la Switch 2", app.lang)
                    onClicked: { app.sendCheats(cheatPop.tid); logOpen = true }
                }
            }
            Dim {
                visible: !!cheatPop.game
                Layout.fillWidth: true; font.pixelSize: 12
                text: cheatPop.game ? app.tr("Title id ", app.lang) + cheatPop.tid + app.tr(" · version du jeu (build id) ", app.lang) + cheatPop.build + " · " + cheatPop.codes.length + app.tr(" code(s)", app.lang) : ""
            }
            Dim { visible: !!cheatPop.err; color: c.warn; font.pixelSize: 13; Layout.fillWidth: true; text: cheatPop.err }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: cheatPop.codes
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    id: cr
                    required property var modelData
                    width: ListView.view.width
                    height: cl.implicitHeight + 20
                    radius: 10
                    color: c.card; border.color: c.line
                    ColumnLayout {
                        id: cl
                        x: 14; y: 10; width: parent.width - 24
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Pill {
                                label: cr.modelData.master ? app.tr("Principal", app.lang) : cr.modelData.on ? app.tr("Activé", app.lang) : app.tr("Coupé", app.lang)
                                on: cr.modelData.on
                                onClicked: if (!cr.modelData.master) app.setCheatOn(cheatPop.tid, cheatPop.build, cr.modelData.index, !cr.modelData.on)
                            }
                            TextField {
                                id: nameField
                                Layout.fillWidth: true
                                text: cr.modelData.name
                                enabled: !cr.modelData.master
                                color: c.text; font.pixelSize: 14
                                background: Rectangle { radius: 8; color: c.bg; border.color: nameField.activeFocus ? c.accent : c.line }
                                onEditingFinished: if (text !== cr.modelData.name) cheatPop.said(app.renameCheat(cheatPop.tid, cheatPop.build, cr.modelData.index, text))
                            }
                            Dim { visible: cr.modelData.simple; text: app.tr("Valeur", app.lang); font.pixelSize: 13 }
                            TextField {
                                id: valueField
                                visible: cr.modelData.simple
                                Layout.preferredWidth: 130
                                text: cr.modelData.value
                                color: c.text; font.pixelSize: 14; font.family: "monospace"
                                background: Rectangle { radius: 8; color: c.bg; border.color: valueField.activeFocus ? c.accent : c.line }
                                onEditingFinished: if (text !== cr.modelData.value) cheatPop.said(app.setCheatValue(cheatPop.tid, cheatPop.build, cr.modelData.index, text))
                            }
                            Btn {
                                text: cheatPop.openLines === cr.modelData.index ? app.tr("Fermer les lignes", app.lang) : app.tr("Lignes…", app.lang); implicitHeight: 34
                                onClicked: cheatPop.openLines = cheatPop.openLines === cr.modelData.index ? -1 : cr.modelData.index
                            }
                            Btn { text: app.tr("Supprimer", app.lang); implicitHeight: 34; onClicked: { app.removeCheat(cheatPop.tid, cheatPop.build, cr.modelData.index); cheatPop.openLines = -1 } }
                        }
                        RowLayout {
                            visible: cheatPop.openLines === cr.modelData.index
                            Layout.fillWidth: true
                            spacing: 8
                            TextArea {
                                id: linesField
                                Layout.fillWidth: true
                                Layout.preferredHeight: Math.max(60, contentHeight + 16)
                                text: cr.modelData.lines
                                color: c.text; font.pixelSize: 13; font.family: "monospace"
                                wrapMode: TextArea.WordWrap
                                background: Rectangle { radius: 8; color: c.bg; border.color: linesField.activeFocus ? c.accent : c.line }
                            }
                            Btn { text: app.tr("Garder ces lignes", app.lang); onClicked: cheatPop.said(app.setCheatLines(cheatPop.tid, cheatPop.build, cr.modelData.index, linesField.text)) }
                        }
                    }
                }
                Dim {
                    anchors.centerIn: parent; width: parent.width - 40; horizontalAlignment: Text.AlignHCenter
                    visible: cheatPop.codes.length === 0
                    text: cheatPop.games.length === 0
                          ? app.tr("Rien de lu pour l'instant : « Lire depuis la console » (par la connexion choisie : USB, FTP ou la carte dans le PC).", app.lang)
                          : app.tr("Pas de code pour cette version du jeu : ajoute-en un ci-dessous.", app.lang)
                }
            }
            RowLayout {
                visible: !!cheatPop.game
                Layout.fillWidth: true
                spacing: 8
                TextField {
                    id: newName
                    Layout.preferredWidth: 260
                    placeholderText: app.tr("Nom du nouveau code", app.lang); placeholderTextColor: c.dim
                    color: c.text; font.pixelSize: 14
                    background: Rectangle { radius: 8; color: c.bg; border.color: newName.activeFocus ? c.accent : c.line }
                }
                TextField {
                    id: newLines
                    Layout.fillWidth: true
                    placeholderText: app.tr("Ses lignes : 04100000 00000010 00000063…", app.lang); placeholderTextColor: c.dim
                    color: c.text; font.pixelSize: 14; font.family: "monospace"
                    background: Rectangle { radius: 8; color: c.bg; border.color: newLines.activeFocus ? c.accent : c.line }
                }
                Btn {
                    text: app.tr("Ajouter", app.lang)
                    onClicked: { var e = app.addCheat(cheatPop.tid, cheatPop.build, newName.text, newLines.text); cheatPop.said(e); if (!e) { newName.text = ""; newLines.text = "" } }
                }
            }
            RowLayout { Item { Layout.fillWidth: true } Btn { text: app.tr("Fermer", app.lang); onClicked: cheatPop.close() } }
        }
    }
    // a newer Retro Switch on GitHub (self_update.py): asked for at start; yes closes the app, puts the new files and opens it again
    Popup {
        id: selfUpdatePop
        objectName: "selfUpdatePop"
        function openIt() { open() }
        readonly property var u: app.selfUpdate
        Connections { target: app; function onSelfUpdateChanged() { if (app.selfUpdate.available) selfUpdatePop.open() } }
        anchors.centerIn: Overlay.overlay
        width: 560
        modal: true
        padding: 24
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            width: parent.width
            spacing: 12
            Text { text: app.tr("Une mise à jour de Retro Switch est là", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 13
                text: (selfUpdatePop.u.date ? app.tr("Version du ", app.lang) + selfUpdatePop.u.date.substring(0, 10) + " " + selfUpdatePop.u.date.substring(11, 16) + " (UTC)" : "") +
                      (selfUpdatePop.u.message ? " : « " + selfUpdatePop.u.message + " »" : "")
            }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 13
                text: app.tr("Retro Switch se ferme, se met à jour, puis se rouvre tout seul. Tes jeux, tes réglages et ce qui est sur la console ne sont pas touchés.", app.lang)
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Plus tard", app.lang); onClicked: { app.skipSelfUpdate(); selfUpdatePop.close() } }
                Btn { primary: true; text: app.tr("Mettre à jour et relancer", app.lang); onClicked: { app.applySelfUpdate(); selfUpdatePop.close(); logOpen = true } }
            }
        }
    }
    // the list of tasks: the one running, then those waiting their turn (each starts by itself when the one before ends)
    // a Switch 1 save onto the Switch 2: into a BreRun slot of a dump's game, or beside JKSV-NS2's backups of an installed game
    FolderDialog { id: saveDirDlg; title: app.tr("La sauvegarde Switch 1 (son dossier, fait par JKSV)", app.lang); onAccepted: savePop.src = selectedFolder }
    FileDialog { id: saveZipDlg; title: app.tr("La sauvegarde Switch 1 (.zip de JKSV)", app.lang); nameFilters: [app.tr("Sauvegarde JKSV (*.zip)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]; onAccepted: savePop.src = selectedFile }
    Popup {
        id: savePop
        property var src: ""
        property string mode: "brerun"
        property string target: ""
        property var dumps: []
        function openIt() { dumps = app.saveDumps(); target = ""; open() }
        anchors.centerIn: Overlay.overlay
        width: 760; height: 600
        modal: true
        padding: 22
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: app.tr("Sauvegarde Switch 1 → Switch 2", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Dim {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12
                text: app.tr("Sur la Switch 1, JKSV range ses sauvegardes dans /JKSV/<le jeu>/<la sauvegarde>/ (un dossier, ou un .zip). Copie-la sur le PC (carte de la Switch 1 dans le PC, ou FTP de JKSV), puis choisis-la ici. Le même jeu, dans sa version Switch 1.", app.lang)
            }
            RowLayout {
                spacing: 8
                Text { text: "1."; color: c.accent; font.pixelSize: 15; font.weight: Font.DemiBold }
                Btn { text: app.tr("Son dossier…", app.lang); onClicked: saveDirDlg.open() }
                Btn { text: app.tr("Son .zip…", app.lang); onClicked: saveZipDlg.open() }
                Dim { Layout.fillWidth: true; font.pixelSize: 12; elide: Text.ElideMiddle; text: savePop.src ? decodeURIComponent(String(savePop.src).replace(app.tr("file:///", app.lang), "").replace("file://", "")) : app.tr("Pas encore choisie", app.lang) }
            }
            RowLayout {
                spacing: 8
                Text { text: "2."; color: c.accent; font.pixelSize: 15; font.weight: Font.DemiBold }
                Pill { label: app.tr("Jeu lancé par NX2 BreRun (dump)", app.lang); on: savePop.mode === "brerun"; onClicked: { savePop.mode = "brerun"; savePop.target = "" } }
                Pill { label: app.tr("Jeu installé (JKSV-NS2)", app.lang); on: savePop.mode === "jksv"; onClicked: { savePop.mode = "jksv"; savePop.target = "" } }
            }
            Dim {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12
                text: savePop.mode === "brerun"
                      ? app.tr("La sauvegarde va dans un emplacement libre de BreRun pour ce jeu (contents/[title id]/saves/direct/slot-N/) : rien n'est écrasé. Il suffira de choisir cet emplacement dans BreRun.", app.lang)
                      : app.tr("JKSV-NS2 doit déjà avoir un dossier pour ce jeu : ouvre-le une fois sur la Switch 2 et fais une sauvegarde du jeu. La sauvegarde Switch 1 va à côté, tu la restaures dans JKSV-NS2.", app.lang)
            }
            Btn { visible: savePop.mode === "jksv"; text: app.jksv.read ? app.tr("Relire les jeux de JKSV-NS2 sur la console", app.lang) : app.tr("Lire les jeux de JKSV-NS2 sur la console", app.lang); onClicked: app.readJksv() }
            Dim { visible: savePop.mode === "jksv" && !!app.jksv.error; color: c.warn; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: app.jksv.error || "" }
            Flickable {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentHeight: targetFlow.implicitHeight
                ScrollBar.vertical: ScrollBar {}
                Flow {
                    id: targetFlow
                    width: parent.width
                    spacing: 8
                    Repeater {
                        model: savePop.mode === "brerun" ? savePop.dumps : (app.jksv.games || [])
                        delegate: Pill {
                            required property var modelData
                            property string key: savePop.mode === "brerun" ? modelData.file : modelData.folder
                            label: savePop.mode === "brerun" ? (modelData.title + (modelData.tid ? "" : app.tr("  (sans title id)", app.lang))) : (modelData.folder + "  (" + modelData.backups.length + ")")
                            on: savePop.target === key
                            opacity: savePop.mode === "brerun" && !modelData.tid ? 0.4 : 1
                            onClicked: if (savePop.mode !== "brerun" || modelData.tid) savePop.target = key
                        }
                    }
                }
                Dim {
                    anchors.centerIn: parent
                    visible: targetFlow.children.length <= 1
                    text: savePop.mode === "brerun" ? app.tr("Aucun dump Switch dans la bibliothèque.", app.lang) : app.jksv.read ? app.tr("Aucun dossier de jeu de JKSV-NS2 sur la console.", app.lang) : ""
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: app.tr("Installer JKSV-NS2", app.lang); visible: savePop.mode === "jksv"; onClicked: app.installJksv() }
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Fermer", app.lang); onClicked: savePop.close() }
                Btn {
                    primary: true
                    enabled: !!savePop.src && savePop.target !== ""
                    text: app.tr("Envoyer la sauvegarde", app.lang)
                    onClicked: {
                        if (savePop.mode === "brerun") app.sendSaveBrerun(savePop.target, savePop.src)
                        else app.sendSaveJksv(savePop.target, savePop.src)
                        savePop.close(); logOpen = true
                    }
                }
            }
        }
    }
    Popup {
        id: queuePop
        anchors.centerIn: Overlay.overlay
        width: 640; height: 480
        modal: true
        padding: 20
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: app.tr("File des tâches", app.lang); color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Dim { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: app.tr("Chaque tâche démarre toute seule quand celle d'avant est finie, même si elle a échoué. Tu peux en ajouter à tout moment : compilations, ROM, envois…", app.lang) }
            Rectangle {
                Layout.fillWidth: true; height: 40; radius: 8; color: c.card2; visible: app.busy
                Text { anchors.verticalCenter: parent.verticalCenter; x: 12; width: parent.width - 24; text: app.tr("En cours : ", app.lang) + app.progressLabel; color: c.accent; font.pixelSize: 13; elide: Text.ElideRight }
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 4
                model: app.queue
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view.width; height: 40; radius: 8; color: c.card
                    Text { anchors.verticalCenter: parent.verticalCenter; x: 12; width: parent.width - 70; text: (index + 1) + ". " + modelData; color: c.text; font.pixelSize: 13; elide: Text.ElideRight }
                    Btn { anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; text: "✕"; implicitHeight: 30; onClicked: app.removeQueued(index) }
                }
                Dim { anchors.centerIn: parent; visible: app.queue.length === 0; text: app.tr("Rien en attente.", app.lang) }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: app.tr("Vider la file", app.lang); visible: app.queue.length > 0; onClicked: app.clearQueue() }
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Fermer", app.lang); onClicked: queuePop.close() }
            }
        }
    }
    // a ROM's cover by hand: libretro's boxes searched by name, or a picture of the player's
    Popup {
        id: coverPop
        property var rom: ({})
        property var found: []
        function openFor(r) { rom = r; query.text = r.title.replace(/\s*[\(\[][^\)\]]*[\)\]]/g, ""); found = []; if (retroSys === "switch") { tdbCode.text = app.gameTdbCode(r.file); tdbErr.text = "" } open(); search() }
        function search() { found = app.coverSearch(retroSys, query.text) }
        anchors.centerIn: Overlay.overlay
        width: 640; height: 560
        modal: true
        padding: 20
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: app.tr("Jaquette de « ", app.lang) + (coverPop.rom.title || "") + " »"; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                TextField {
                    id: query
                    Layout.fillWidth: true
                    color: c.text; font.pixelSize: 14
                    placeholderText: app.tr("Nom du jeu (en anglais souvent : libretro suit No-Intro)", app.lang)
                    background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                    onAccepted: coverPop.search()
                }
                Btn { text: app.tr("Chercher", app.lang); onClicked: coverPop.search() }
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 4
                model: coverPop.found
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width; height: 36; radius: 8
                    color: cm.containsMouse ? c.card2 : c.card
                    Text { anchors.verticalCenter: parent.verticalCenter; x: 12; width: parent.width - 24; text: modelData.name; color: c.text; font.pixelSize: 13; elide: Text.ElideRight }
                    MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: { app.pickCover(retroSys, coverPop.rom.file, modelData.repo, modelData.name); coverPop.close() } }
                }
                Dim { anchors.centerIn: parent; visible: coverPop.found.length === 0; text: app.tr("Aucune jaquette trouvée : essaie un autre nom, ou une image à toi.", app.lang) }
            }
            RowLayout {  // (a Switch game: its code on GameTDB, when its name isn't enough to find it there)
                visible: retroSys === "switch"
                Layout.fillWidth: true
                spacing: 8
                Dim { text: app.tr("Code GameTDB :", app.lang); font.pixelSize: 13 }
                TextField {
                    id: tdbCode
                    Layout.preferredWidth: 120
                    color: c.text; font.pixelSize: 14; font.family: "monospace"
                    placeholderText: app.tr("AAACA", app.lang)
                    background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                }
                Btn { text: app.tr("Garder", app.lang); onClicked: { var e = app.setGameTdbCode(coverPop.rom.file, tdbCode.text); tdbErr.text = e; if (!e) coverPop.close() } }
                Dim { id: tdbErr; color: c.warn; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                      text: ""; visible: text !== "" }
                Dim { visible: tdbErr.text === ""; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                      text: app.tr("celui de l'adresse de sa page (gametdb.com/Switch/AAACA)", app.lang) }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: app.tr("Image sur ce PC…", app.lang); onClicked: coverFileDlg.open() }
                Btn { text: app.tr("Image en URL…", app.lang); onClicked: { coverUrl.text = ""; coverUrlPop.open(); coverUrl.forceActiveFocus() } }
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Fermer", app.lang); onClicked: coverPop.close() }
            }
        }
    }
    // a port's picture: a file of this PC, a link, or the picture copied in the browser
    Popup {
        id: portImgPop
        function go() {
            if (!portImgUrl.text.trim()) return
            app.setPortImageUrl(retroSys, portImgUrl.text.trim())
            logOpen = true
            portImgPop.close()
        }
        anchors.centerIn: Overlay.overlay
        width: 600
        modal: true
        padding: 20
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: curPort ? app.tr("L'image de ", app.lang) + curPort.game + app.tr(" dans le menu (onglet Portages)", app.lang) : ""; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Dim { text: app.tr("Une image de ce PC, un lien (sur le site : clic droit sur l'image → « Copier l'adresse de l'image », puis Ctrl+V ici), ou l'image copiée (clic droit → « Copier l'image », puis « Coller l'image copiée »). Elle est réduite et envoyée sur la console.", app.lang); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            TextField {
                id: portImgUrl
                Layout.fillWidth: true
                color: c.text; font.pixelSize: 14
                placeholderText: app.tr("https://…/jaquette.jpg", app.lang)
                selectByMouse: true
                background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                onAccepted: portImgPop.go()
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: app.tr("Image sur ce PC…", app.lang); onClicked: { portImgPop.close(); portImgDlg.open() } }
                Btn {
                    text: app.tr("Coller l'image copiée", app.lang)
                    onClicked: {
                        var said = app.portImageFromClipboard(retroSys)
                        if (said === "ok") { logOpen = true; portImgPop.close() }
                        else if (said.indexOf("url:") === 0) portImgUrl.text = said.substring(4)
                    }
                }
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Annuler", app.lang); onClicked: portImgPop.close() }
                Btn { text: app.tr("Télécharger", app.lang); enabled: portImgUrl.text.trim().length > 0; onClicked: portImgPop.go() }
            }
        }
    }
    // Triforge's mods: its catalogue (Lejiww/Triforge-mods), each onto the card where the game installs it at its start
    Popup {
        id: tfModsPop
        objectName: "tfModsPop"
        function openIt() { app.loadTfMods(false); open() }
        anchors.centerIn: Overlay.overlay
        width: 720; height: 620
        modal: true
        padding: 20
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: app.tr("Mods de Triforge", app.lang); color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Dim {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                text: app.tr("Le catalogue officiel de Triforge. Un mod envoyé est installé par le jeu à son prochain démarrage, puis se règle dans ses options (Mods). Pas encore essayés sur la Switch 2 : leur code y tourne interprété, donc plus lentement que sur PC. Leurs textes s'affichent en français (traduction de Retro Switch, envoyée avec chaque mod ; les plus gros arrivent au fur et à mesure). Ceux marqués « ROM NES » te demandent ta propre ROM la première fois : envoie-la avec « ROM NES… », puis choisis-la dans « Téléchargements ». Ce qui passe par Internet (Archipelago, alttpr.com) ne marche pas : la console reste hors ligne ; le Randomizer a aussi son propre générateur, qui s’en passe.", app.lang)
            }
            Dim { Layout.fillWidth: true; visible: app.tfMods.loading; text: app.tr("Lecture du catalogue…", app.lang) }
            Dim { Layout.fillWidth: true; visible: app.tfMods.error !== ""; wrapMode: Text.WordWrap; color: c.missing; text: app.tr("Catalogue illisible : ", app.lang) + app.tfMods.error }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: app.tfMods.list
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width - 12; height: col.implicitHeight + 20; radius: 10; color: c.card
                    ColumnLayout {
                        id: col
                        x: 12; y: 10; width: parent.width - 24 - acts.width - 10
                        spacing: 3
                        Text {
                            Layout.fillWidth: true; elide: Text.ElideRight
                            text: modelData.name + "  " + modelData.version + (modelData.needs_rom ? app.tr("  · ROM NES", app.lang) : "")
                            color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                        Dim { Layout.fillWidth: true; font.pixelSize: 12; text: app.tr("par ", app.lang) + modelData.author + " · " + (modelData.size / 1e6).toFixed(1) + app.tr(" Mo", app.lang) + (modelData.installed ? app.tr(" · sur la console : ", app.lang) + modelData.installed : "") }
                        Dim { Layout.fillWidth: true; font.pixelSize: 12; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight; text: modelData.about }
                    }
                    Column {
                        id: acts
                        anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        spacing: 6
                        Btn {
                            width: 150
                            text: !modelData.installed ? app.tr("Installer", app.lang) : modelData.installed !== modelData.version ? app.tr("Mettre à jour", app.lang) : app.tr("Réinstaller", app.lang)
                            primary: !modelData.installed
                            alert: modelData.installed && modelData.installed !== modelData.version ? "update" : ""
                            onClicked: { app.installTfMod(modelData.id); logOpen = true }
                        }
                        Btn { width: 150; visible: modelData.installed !== ""; text: app.tr("Retirer", app.lang); onClicked: { app.removeTfMod(modelData.id); logOpen = true } }
                        Btn { width: 150; visible: modelData.website !== ""; text: app.tr("Sa page", app.lang); onClicked: app.openUrl(modelData.website) }
                    }
                }
                Dim { anchors.centerIn: parent; visible: !app.tfMods.loading && app.tfMods.list.length === 0 && app.tfMods.error === ""; text: app.tr("Aucun mod.", app.lang) }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: app.tr("Actualiser", app.lang); enabled: !app.tfMods.loading; onClicked: app.loadTfMods(true) }
                Btn {
                    text: app.tr("ROM NES…", app.lang)
                    onClicked: tfRomDlg.open()
                    ToolTip.text: app.tr("Ta ROM NES (.nes) sur la console, dans le dossier « Téléchargements » que le jeu montre quand un mod la demande", app.lang)
                    ToolTip.visible: hovered; ToolTip.delay: 400
                }
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Fermer", app.lang); onClicked: tfModsPop.close() }
            }
        }
    }
    // a cover from a link: the app downloads it, makes it small, names it after the ROM and puts it in the covers folder
    Popup {
        id: coverUrlPop
        function go() {
            if (!coverUrl.text.trim()) return
            app.coverFromUrl(retroSys, coverPop.rom.file, coverUrl.text.trim())
            coverUrlPop.close(); coverPop.close()
        }
        anchors.centerIn: Overlay.overlay
        width: 600
        modal: true
        padding: 20
        background: Rectangle { color: c.side; radius: 16; border.color: c.line }
        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text { text: app.tr("Jaquette depuis un lien", app.lang); color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Dim { text: app.tr("Sur le site, clic droit sur l'image → « Copier l'adresse de l'image », puis colle-la ici (Ctrl+V). L'image est téléchargée, réduite, renommée comme la ROM et rangée avec les jaquettes.\nSi le site refuse le téléchargement : clic droit sur l'image → « Copier l'image », puis « Coller l'image copiée ».", app.lang); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            TextField {
                id: coverUrl
                Layout.fillWidth: true
                color: c.text; font.pixelSize: 14
                placeholderText: app.tr("https://…/jaquette.jpg", app.lang)
                selectByMouse: true
                background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                onAccepted: coverUrlPop.go()
            }
            RowLayout {
                Layout.fillWidth: true
                Btn {
                    text: app.tr("Coller l'image copiée", app.lang)
                    onClicked: {
                        var said = app.coverFromClipboard(retroSys, coverPop.rom.file)
                        if (said === "ok") { coverUrlPop.close(); coverPop.close() }
                        else if (said.indexOf("url:") === 0) coverUrl.text = said.substring(4)
                    }
                }
                Item { Layout.fillWidth: true }
                Btn { text: app.tr("Annuler", app.lang); onClicked: coverUrlPop.close() }
                Btn { text: app.tr("Télécharger", app.lang); enabled: coverUrl.text.trim().length > 0; onClicked: coverUrlPop.go() }
            }
        }
    }
    FileDialog {
        id: biosDlg
        title: app.tr("Le BIOS de la console (scph5502.bin pour une PlayStation européenne…)", app.lang)
        fileMode: FileDialog.OpenFiles
        nameFilters: [app.tr("BIOS (*.bin *.BIN)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: app.installBios(retroSys, selectedFiles)
    }
    FileDialog {
        id: firmDlg
        title: app.tr("Les fichiers du firmware de la PS Vita (PSP2UPDAT.PUP, PSVUPDAT.PUP…)", app.lang)
        fileMode: FileDialog.OpenFiles
        nameFilters: [app.tr("Firmware (*.PUP *.pup)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: { app.vitaFirmware(selectedFiles); logOpen = true }
    }
    FileDialog {
        id: pickDlg
        property string key
        onAccepted: app.requirementPick(key, selectedFile)
    }
    FolderDialog {
        id: pickDirDlg
        property string key
        onAccepted: app.requirementPick(key, selectedFolder)
    }

    FileDialog {
        id: ootDlg
        title: app.tr("Ocarina of Time (Switch 2) : son .nup", app.lang)
        nameFilters: [app.tr("Ocarina of Time (*.nup *.nx)", app.lang), app.tr("Tous les fichiers (*)", app.lang)]
        onAccepted: app.randoPickGame(selectedFile)
    }

    // ---------------------------------------------------------------- layout: sidebar, page, job bar
    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 232
            color: c.side
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 6
                RowLayout {
                    spacing: 10
                    Layout.bottomMargin: 22
                    Image {  // the logo's Joy-Con (tools/make_logo.py)
                        source: "logo.png"
                        Layout.preferredHeight: 46
                        Layout.preferredWidth: 46 * sourceSize.width / Math.max(1, sourceSize.height)
                        fillMode: Image.PreserveAspectFit
                        smooth: true; mipmap: true
                    }
                    ColumnLayout {
                        spacing: 0
                        Text { text: app.tr("Retro Switch", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                        Text { text: app.tr("v", app.lang) + app.version; color: c.dim; font.pixelSize: 12 }
                    }
                }
                Repeater {
                    model: [
                        { id: "home", label: app.tr("Accueil", app.lang), glyph: "◆" },
                        { id: "games", label: app.tr("Jeux 3DS", app.lang), glyph: "▲" },
                        { id: "retro", label: app.tr("Consoles rétro", app.lang), glyph: "●" },
                        { id: "rando", label: app.tr("Randomizer OoT", app.lang), glyph: "✦" },
                        { id: "console", label: app.tr("Console", app.lang), glyph: "⇄" },
                        { id: "setup", label: app.tr("Prérequis", app.lang), glyph: "✓" },
                        { id: "settings", label: app.tr("Réglages", app.lang), glyph: "≡" }
                    ]
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        height: 44
                        radius: 12
                        color: page === modelData.id ? c.card2 : (nav.containsMouse ? c.card : "transparent")
                        Rectangle { visible: page === modelData.id; width: 4; height: 22; radius: 2; color: c.accent; anchors.verticalCenter: parent.verticalCenter; x: 2 }
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            x: 16
                            spacing: 14
                            Text { text: modelData.glyph; color: page === modelData.id ? c.accent : c.dim; font.pixelSize: 15; width: 16 }
                            Text { text: modelData.label; color: page === modelData.id ? c.text : c.dim; font.pixelSize: 15 }
                        }
                        MouseArea {
                            id: nav
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { page = modelData.id; if (page === "setup") app.checkRequirements(); if (page === "rando") app.randoLoad(false) }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Card {
                    Layout.fillWidth: true
                    height: 78
                    color: c.bg
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 2
                        Text { text: app.tr("Connexion", app.lang); color: c.dim; font.pixelSize: 12 }
                        Text {
                            text: ({ usb: app.tr("USB", app.lang), ftp: app.tr("Wi-Fi (FTP)", app.lang), sd: app.tr("Carte SD", app.lang), folder: app.tr("Dossier", app.lang) })[app.settings.a_link] || app.tr("USB", app.lang)
                            color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold
                        }
                        Text { text: app.linkInfo || app.tr("pas encore testée", app.lang); color: c.dim; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: ["home", "games", "retro", "rando", "console", "setup", "settings"].indexOf(page)
                Component.onCompleted: if (page === "rando") app.randoLoad(false)

                // ---------------------------------------------------------------- home
                Flickable {
                    contentHeight: homeCol.implicitHeight + 64
                    clip: true
                    ColumnLayout {
                        id: homeCol
                        x: 40; y: 36
                        width: parent.width - 80
                        spacing: 22
                        Heading { text: app.tr("Bienvenue dans Retro Switch", app.lang) }
                        Dim {
                            Layout.fillWidth: true
                            text: app.tr("Tes jeux 3DS recompilés pour la Switch et la Switch 2, tes jeux rétro (de la Game Boy à la PS Vita) avec leurs émulateurs, tes dumps Switch et les portages : tout se range dans un seul menu sur la console, Retro Switch.", app.lang)
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 3
                            columnSpacing: 18
                            rowSpacing: 18
                            Repeater {
                                model: [
                                    { title: app.tr("Jeux 3DS", app.lang), value: app.games.length, sub: app.tr("compilés ou prêts à l'être", app.lang), go: "games", tone: c.red },
                                    { title: app.tr("Consoles rétro", app.lang), value: app.romCount(), sub: app.tr("ROM dans ta bibliothèque", app.lang), go: "retro", tone: "#7C4DFF" },
                                    { title: app.tr("Console", app.lang), value: ({ usb: app.tr("USB", app.lang), ftp: app.tr("Wi-Fi", app.lang), sd: app.tr("SD", app.lang), folder: app.tr("Dossier", app.lang) })[app.settings.a_link] || app.tr("USB", app.lang), sub: app.tr("connexion choisie", app.lang), go: "console", tone: c.accent }
                                ]
                                delegate: Card {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    height: 150
                                    Rectangle { width: 6; height: parent.height - 40; radius: 3; x: 18; y: 20; color: modelData.tone }
                                    ColumnLayout {
                                        x: 40; y: 22
                                        spacing: 4
                                        Text { text: modelData.title; color: c.dim; font.pixelSize: 14 }
                                        Text { text: String(modelData.value); color: c.text; font.pixelSize: 36; font.weight: Font.DemiBold }
                                        Text { text: modelData.sub; color: c.dim; font.pixelSize: 13 }
                                    }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page = modelData.go }
                                }
                            }
                        }
                        Text { text: app.tr("Pour commencer", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold; Layout.topMargin: 8 }
                        Repeater {
                            model: [
                                { n: "1", t: app.tr("Vérifie les prérequis", app.lang), d: app.tr("devkitPro et ses paquets Switch pour compiler les jeux 3DS. Les consoles rétro n'en ont pas besoin.", app.lang), go: "setup" },
                                { n: "2", t: app.tr("Installe le menu sur la console", app.lang), d: app.tr("Ouvre Retro Switch sur la Switch (R en lançant un jeu), branche le câble USB ou choisis le Wi-Fi, puis « Installer le menu ».", app.lang), go: "console" },
                                { n: "3", t: app.tr("Ajoute des jeux", app.lang), d: app.tr("Un dump 3DS à compiler, ou des ROM rétro avec leurs jaquettes et leur émulateur : ils partent sur la console d'un clic.", app.lang), go: "games" }
                            ]
                            delegate: Card {
                                required property var modelData
                                Layout.fillWidth: true
                                height: 82
                                Rectangle {
                                    x: 20; anchors.verticalCenter: parent.verticalCenter
                                    width: 38; height: 38; radius: 19; color: c.card2
                                    Text { anchors.centerIn: parent; text: modelData.n; color: c.accent; font.pixelSize: 16; font.bold: true }
                                }
                                ColumnLayout {
                                    x: 76; width: parent.width - 220
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 3
                                    Text { text: modelData.t; color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                                    Dim { text: modelData.d; Layout.fillWidth: true; font.pixelSize: 13; elide: Text.ElideRight; maximumLineCount: 2 }
                                }
                                Btn { text: app.tr("Ouvrir", app.lang); anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter; onClicked: { page = modelData.go; if (page === "setup") app.checkRequirements() } }
                            }
                        }
                    }
                }

                // ---------------------------------------------------------------- 3DS games
                RowLayout {
                    spacing: 0
                    ColumnLayout {
                        Layout.fillHeight: true
                        Layout.fillWidth: false
                        Layout.preferredWidth: 420
                        Layout.maximumWidth: 420
                        Layout.margins: 28
                        spacing: 14
                        Heading { text: app.tr("Jeux 3DS", app.lang) }
                        RowLayout {
                            spacing: 10
                            Btn { text: app.tr("Ajouter des dumps…", app.lang); primary: true; onClicked: dumpDlg.open() }
                            Btn { text: app.tr("Dossier des jeux", app.lang); onClicked: app.openFolder(app.settings.m_games) }
                        }
                        // several games at once: the ticked ones
                        RowLayout {
                            visible: app.games.length > 0
                            spacing: 8
                            Toggle {
                                label: app.selection.length ? app.selection.length + app.tr(" coché(s)", app.lang) : app.tr("Tout cocher", app.lang)
                                on: app.selection.length > 0 && app.selection.length === app.games.length
                                onClicked: app.selectAll(!(app.selection.length === app.games.length))
                            }
                            Item { Layout.fillWidth: true }
                            Btn { text: app.tr("Compiler", app.lang); implicitHeight: 34; enabled: app.selection.length > 0; onClicked: app.buildSelected() }
                            Btn { text: app.tr("Envoyer", app.lang); implicitHeight: 34; enabled: app.selection.length > 0; onClicked: app.sendSelected() }
                        }
                        ListView {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 8
                            model: app.games
                            delegate: Rectangle {
                                id: gd
                                required property var modelData
                                property bool ticked: app.selection.indexOf(modelData.key) >= 0
                                width: ListView.view.width
                                height: 72
                                radius: 14
                                color: selectedGame === modelData.key ? c.card2 : (gm.containsMouse ? c.card : "transparent")
                                border.color: selectedGame === modelData.key ? c.accent : "transparent"
                                MouseArea { id: gm; anchors.fill: parent; hoverEnabled: true; onClicked: selectedGame = modelData.key }
                                Rectangle {
                                    x: 12; anchors.verticalCenter: parent.verticalCenter
                                    width: 22; height: 22; radius: 6
                                    color: gd.ticked ? c.accent : "transparent"
                                    border.color: gd.ticked ? c.accent : c.dim
                                    Text { anchors.centerIn: parent; text: gd.ticked ? "✓" : ""; color: "#0B0D10"; font.bold: true; font.pixelSize: 13 }
                                    MouseArea { anchors.fill: parent; anchors.margins: -8; cursorShape: Qt.PointingHandCursor; onClicked: app.toggleSelect(modelData.key) }
                                }
                                Image {
                                    x: 46; anchors.verticalCenter: parent.verticalCenter
                                    width: 48; height: 48
                                    source: modelData.icon ? "data:image/png;base64," + modelData.icon : ""
                                    smooth: false
                                }
                                ColumnLayout {
                                    x: 106; width: parent.width - 118
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 4
                                    Text { text: modelData.name; color: c.text; font.pixelSize: 15; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Row {
                                        spacing: 6
                                        Rectangle {
                                            visible: gd.modelData.pending === true
                                            width: nt.implicitWidth + 14; height: 20; radius: 10; color: Qt.rgba(0, 0.76, 0.89, 0.18)
                                            Text { id: nt; anchors.centerIn: parent; text: app.tr("Nouveau dump", app.lang); font.pixelSize: 11; color: c.accent }
                                        }
                                        Repeater {
                                            model: gd.modelData.pending ? [] : [{ k: "switch", t: app.tr("Switch", app.lang) }, { k: "switch2", t: app.tr("Switch 2", app.lang) }]
                                            delegate: Rectangle {
                                                required property var modelData
                                                property bool done: gd.modelData.built[modelData.k] === true
                                                width: bt.implicitWidth + 14; height: 20; radius: 10
                                                color: done ? Qt.rgba(0.24, 0.86, 0.52, 0.18) : c.card
                                                Text { id: bt; anchors.centerIn: parent; text: modelData.t; font.pixelSize: 11; color: parent.done ? c.ok : c.dim }
                                            }
                                        }
                                        Rectangle {
                                            visible: gd.modelData.missing_sys !== undefined && gd.modelData.missing_sys.length > 0
                                            width: st.implicitWidth + 14; height: 20; radius: 10; color: Qt.rgba(1, 0.6, 0.2, 0.2)
                                            Text { id: st; anchors.centerIn: parent; text: app.tr("Fichiers 3DS manquants", app.lang); font.pixelSize: 11; color: c.warn }
                                        }
                                        Rectangle {
                                            visible: gd.modelData.mods > 0
                                            width: mt.implicitWidth + 14; height: 20; radius: 10; color: Qt.rgba(0.49, 0.3, 1, 0.2)
                                            Text { id: mt; anchors.centerIn: parent; text: gd.modelData.mods + app.tr(" mod", app.lang) + (gd.modelData.mods > 1 ? "s" : ""); font.pixelSize: 11; color: "#B39DFF" }
                                        }
                                    }
                                }
                            }
                            Dim {
                                anchors.centerIn: parent
                                width: parent.width - 40
                                horizontalAlignment: Text.AlignHCenter
                                visible: app.games.length === 0
                                text: app.tr("Aucun jeu pour l'instant.\nAjoute les dumps de tes jeux 3DS (.3ds, .cci, .cia) : un ou plusieurs à la fois.", app.lang)
                            }
                        }
                    }
                    Rectangle { Layout.fillHeight: true; width: 1; color: c.line }
                    Flickable {
                        id: detail
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        contentHeight: dcol.implicitHeight + 72
                        property var info: {
                            for (var i = 0; i < app.games.length; i++) if (app.games[i].key === selectedGame) return app.games[i]
                            return null
                        }
                        property bool isDump: info !== null && info.pending === true
                        property int modStamp: 0
                        property var mods: { modStamp; app.games; return info ? app.modsOf(info.key) : [] }
                        Dim {
                            x: (detail.width - width) / 2; y: detail.height / 2 - 20
                            visible: detail.info === null
                            text: app.tr("Choisis un jeu à gauche, ou ajoute des dumps.", app.lang)
                        }
                        ColumnLayout {
                            id: dcol
                            visible: detail.info !== null
                            x: 36; y: 36
                            width: detail.width - 72
                            spacing: 18
                            RowLayout {
                                spacing: 20
                                Rectangle {
                                    width: 112; height: 112; radius: 18; color: c.card2
                                    Image {
                                        anchors.centerIn: parent; width: 96; height: 96; smooth: false
                                        source: detail.info && detail.info.icon ? "data:image/png;base64," + detail.info.icon : ""
                                    }
                                }
                                ColumnLayout {
                                    spacing: 6
                                    Layout.fillWidth: true
                                    Text { text: detail.info ? (detail.info.name || app.tr("Jeu sans nom", app.lang)) : ""; color: c.text; font.pixelSize: 24; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                    Dim { text: detail.info ? (detail.info.publisher || "") : "" }
                                    Dim { text: detail.info ? (app.tr("Title ID ", app.lang) + (detail.info.title_id || "?") + app.tr(" · games/", app.lang) + detail.info.key) : ""; font.family: "monospace"; font.pixelSize: 12 }
                                    Text {
                                        visible: detail.isDump
                                        text: detail.info && detail.info.error ? ("⚠ " + detail.info.error) : (detail.info && detail.info.encrypted ? app.tr("Dump chiffré : tes clés 3DS (boot9.bin, seeddb.bin) le déchiffrent", app.lang) : app.tr("Nouveau dump : il sera extrait puis compilé", app.lang))
                                        color: detail.info && detail.info.error ? c.warn : c.dim; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true
                                    }
                                }
                            }
                            Rectangle {
                                visible: detail.info !== null && detail.info.missing_sys !== undefined && detail.info.missing_sys.length > 0
                                Layout.fillWidth: true
                                implicitHeight: sysrow.implicitHeight + 24
                                radius: 12
                                color: Qt.rgba(1, 0.6, 0.2, 0.12)
                                border.color: c.warn
                                RowLayout {
                                    id: sysrow
                                    x: 14; y: 12; width: parent.width - 28
                                    spacing: 12
                                    Text {
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        color: c.text; font.pixelSize: 13
                                        text: app.tr("Ce jeu a besoin des fichiers système de la 3DS (", app.lang) + (detail.info && detail.info.missing_sys && detail.info.missing_sys.indexOf("0004009b00010202") >= 0 ? app.tr("données Mii", app.lang) : app.tr("archives système", app.lang)) + app.tr(") : sans eux il s'arrête au démarrage. Importe-les depuis le dossier d'Azahar ou de Citra, celui de l'ancienne version 3Dii U, ou ta 3DS (GodMode9 : CTRNAND/title), puis renvoie le jeu.", app.lang)
                                    }
                                    Btn { text: app.tr("Importer…", app.lang); onClicked: { pickDirDlg.key = "sysarc"; pickDirDlg.open() } }
                                }
                            }
                            Card {
                                Layout.fillWidth: true
                                implicitHeight: tcol.implicitHeight + 40
                                ColumnLayout {
                                    id: tcol
                                    x: 20; y: 20; width: parent.width - 40
                                    spacing: 12
                                    Text { text: app.tr("Pour quelle console ?", app.lang); color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                                    Row {
                                        spacing: 10
                                        Repeater {
                                            model: [{ k: "switch", t: app.tr("Switch", app.lang) }, { k: "switch2", t: app.tr("Switch 2", app.lang) }, { k: "both", t: app.tr("Les deux", app.lang) }]
                                            delegate: Pill { required property var modelData; label: modelData.t; on: app.settings.a_target === modelData.k; onClicked: app.set("a_target", modelData.k) }
                                        }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        visible: app.ounceMissing && (app.settings.a_target === "switch2" || app.settings.a_target === "both")
                                        spacing: 12
                                        Text {
                                            Layout.fillWidth: true
                                            wrapMode: Text.WordWrap
                                            color: c.warn
                                            font.pixelSize: 13
                                            text: app.tr("Le kit Switch 2 (ounce-devkit) n'est pas encore sur ce PC : il faut l'installer une fois pour compiler pour la Switch 2.", app.lang)
                                        }
                                        Btn { text: app.tr("Installer le kit Switch 2", app.lang); implicitHeight: 34; onClicked: app.installOunce() }
                                    }
                                    Toggle { label: app.tr("L'envoyer à la console une fois compilé", app.lang); on: app.settings.a_send_after === true; onClicked: app.set("a_send_after", !on) }
                                }
                            }
                            Card {
                                Layout.fillWidth: true
                                implicitHeight: mcol.implicitHeight + 40
                                ColumnLayout {
                                    id: mcol
                                    x: 20; y: 20; width: parent.width - 40
                                    spacing: 10
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: app.tr("Mods", app.lang); color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                        Btn { text: app.tr("Fichiers…", app.lang); implicitHeight: 34; onClicked: modFileDlg.open() }
                                        Btn { text: app.tr("Dossier…", app.lang); implicitHeight: 34; onClicked: modDirDlg.open() }
                                        Btn { text: app.tr("Depuis Azahar/Citra", app.lang); implicitHeight: 34; onClicked: app.importEmuMod(selectedGame) }
                                    }
                                    Dim {
                                        visible: detail.mods.length === 0
                                        Layout.fillWidth: true
                                        font.pixelSize: 12
                                        text: app.tr("Mods au format de Luma (un dossier avec romfs/, code.ips ou code.bps, exheader.bin), patchs .ips/.bps, archives .zip, et packs de textures (Citra/Azahar). Ce qui se compile dans le jeu demande son dump ; les packs de textures vont sur la carte. Un randomizer (OoT3D Randomizer…) : lance son .3dsx dans Azahar, génère une graine, puis « Depuis Azahar/Citra ».", app.lang)
                                    }
                                    Repeater {
                                        model: detail.mods
                                        delegate: Rectangle {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            implicitHeight: mrow.implicitHeight + 16
                                            radius: 10
                                            color: c.bg
                                            RowLayout {
                                                id: mrow
                                                x: 12; y: 8; width: parent.width - 24
                                                spacing: 10
                                                Text { text: modelData.ok ? "✓" : "⚠"; color: modelData.ok ? c.ok : c.warn; font.pixelSize: 14 }
                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 1
                                                    Text { text: modelData.name; color: c.text; font.pixelSize: 13; elide: Text.ElideMiddle; Layout.fillWidth: true }
                                                    Text {
                                                        text: modelData.ok ? modelData.built.concat(modelData.card).join(" · ") : modelData.error
                                                        color: modelData.ok ? c.dim : c.warn; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true
                                                    }
                                                }
                                                Btn { text: app.tr("Retirer", app.lang); implicitHeight: 30; onClicked: { app.removeMod(selectedGame, modelData.path); detail.modStamp++ } }
                                            }
                                        }
                                    }
                                }
                                Connections { target: app; function onChanged() { detail.modStamp++ } }
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 10
                                Btn { text: app.tr("Compiler", app.lang); primary: true; onClicked: app.buildGame(selectedGame) }
                                Btn { visible: !detail.isDump; text: app.tr("Envoyer à la console", app.lang); onClicked: app.sendGame(selectedGame) }
                                Btn { visible: !detail.isDump; text: app.tr("Code manquant (console)", app.lang); onClicked: app.missingCode(selectedGame) }
                                Btn { visible: !detail.isDump; text: app.tr("Log de la console", app.lang); onClicked: { app.gameLog(selectedGame); logOpen = true } }
                                Btn { visible: !detail.isDump; text: app.tr("Le .nro (sur ce PC)", app.lang); onClicked: app.openCardFolder(selectedGame) }
                                Btn { visible: !detail.isDump; text: app.tr("Dossier du jeu", app.lang); onClicked: app.openGameFolder(selectedGame) }
                                Btn { visible: detail.isDump; text: app.tr("Retirer de la liste", app.lang); onClicked: app.forgetPending(selectedGame) }
                            }
                            Dim {
                                Layout.fillWidth: true
                                text: app.tr("La première compilation d'un jeu prend du temps (la traduction de tout son code). Pour plusieurs jeux d'un coup, coche-les à gauche : ils passent l'un après l'autre, et un échec n'arrête pas les suivants. Si un jeu s'arrête sur la console, « Code manquant » lit ce qui lui a manqué et le recompile ; en attendant, ce code est interprété.", app.lang)
                                font.pixelSize: 12
                            }
                        }
                    }
                }

                // ---------------------------------------------------------------- older consoles
                ColumnLayout {
                    spacing: 16
                    Layout.margins: 0
                    Item { height: 12 }
                    Heading { text: app.tr("Consoles rétro", app.lang); Layout.leftMargin: 36 }
                    Item { height: 4 }
                    Section {
                        title: app.tr("CONSOLE", app.lang)
                        tone: "#00C3E3"
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: app.systems.filter(x => !x.port)
                                delegate: Pill { required property var modelData; label: modelData.name; tone: modelData.color; on: retroSys === modelData.id; alert: sysAlert(modelData); onClicked: retroSys = modelData.id }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Btn {
                                text: app.tr("Vérifier les homebrews", app.lang); implicitHeight: 34; onClicked: { app.checkPrograms(); logOpen = true }
                                ToolTip.text: app.tr("Lit la console (ce qui y est) et GitHub (les nouvelles versions) : en rose ce qui manque, en vert ce qui a une mise à jour", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Dim {
                                Layout.fillWidth: true; font.pixelSize: 12; wrapMode: Text.WordWrap
                                property var counts: { var st = app.progState || {}, m = 0, u = 0; for (var k in st) { var v = st[k]; if (!v) continue; if (v.state === "missing") m++; else if (v.state === "update") u++ } return [m, u] }
                                text: (counts[0] || counts[1]) ? counts[0] + app.tr(" à installer (en rose) · ", app.lang) + counts[1] + app.tr(" à mettre à jour (en vert)", app.lang)
                                                               : app.tr("Les homebrews de la console sont à jour (ou pas encore vérifiés sur la console)", app.lang)
                            }
                        }
                    }
                    // the ports: games remade to run as programs of their own (one tab for them all in the menu: « Portages »)
                    Section {
                        title: app.tr("PORTAGES", app.lang)
                        tone: "#F5A524"
                        Dim {
                            Layout.fillWidth: true; font.pixelSize: 13; wrapMode: Text.WordWrap
                            text: app.tr("Des jeux refaits pour tourner sur la console comme un programme à eux (Switch 2, kaiHEN). Il leur faut ta propre copie du jeu ; le menu les range dans l'onglet « Portages ».", app.lang)
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: app.systems.filter(x => x.port)
                                delegate: Pill { required property var modelData; label: modelData.name; tone: modelData.color; on: retroSys === modelData.id; alert: sysAlert(modelData); onClicked: retroSys = modelData.id }
                            }
                            Repeater {
                                model: app.ports
                                delegate: Pill { required property var modelData; label: modelData.game; tone: "#F5A524"; on: retroSys === modelData.id; alert: alertOf(modelData.id); onClicked: retroSys = modelData.id }
                            }
                        }
                    }
                    Section {
                        visible: !!curPort
                        title: curPort ? curPort.game.toUpperCase() + " · " + curPort.program : ""
                        tone: "#F5A524"
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 14
                            Image {  // (its picture in the menu, the player's: « Image… »)
                                visible: !!curPort && curPort.image !== ""
                                source: curPort && curPort.image ? "file:///" + curPort.image.replace(/\\/g, "/").replace(/^\//, "") : ""
                                Layout.preferredWidth: 96; Layout.preferredHeight: 128
                                fillMode: Image.PreserveAspectFit; cache: false; asynchronous: true
                            }
                            Dim { Layout.fillWidth: true; font.pixelSize: 13; wrapMode: Text.WordWrap; text: curPort ? curPort.notes : "" }
                        }
                        Dim {
                            Layout.fillWidth: true; font.pixelSize: 12; wrapMode: Text.WordWrap
                            text: !curPort ? "" : (curPort.needs ? app.tr("Il lui faut ", app.lang) + curPort.needs + ". " : "")
                                  + (curPort.tested ? app.tr("Testé sur Switch 2 par son auteur. ", app.lang) : "")
                                  + app.tr("Switch 2 avec kaiHEN seulement.", app.lang)
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            Btn {
                                text: !curPort ? "" : alertOf(curPort.id) === "update" ? verb(curPort.id, curPort.program)
                                      : curPort.build ? (curPort.installed ? app.tr("Recompiler et réinstaller", app.lang) : app.tr("Compiler et installer", app.lang))
                                      : curPort.installed ? app.tr("Réinstaller ", app.lang) + curPort.program : app.tr("Installer ", app.lang) + curPort.program
                                alert: curPort ? alertOf(curPort.id) : ""
                                primary: !!curPort && !curPort.installed && (!curPort.build || !!curPort.data)
                                onClicked: { app.installPort(retroSys); logOpen = true }
                                ToolTip.text: curPort && curPort.build
                                              ? app.tr("Le compile sur ce PC avec WSL (Ubuntu), à partir de tes fichiers, puis le met sur la console. La première fois : plusieurs heures (les outils, puis le code du jeu)", app.lang)
                                              : app.tr("Télécharge sa dernière version sur GitHub et la met sur la console", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: !!curPort && curPort.pick !== ""
                                text: curPort && curPort.pick === "folder" ? app.tr("Ajouter ton jeu (dossier)…", app.lang) : app.tr("Ajouter ton jeu…", app.lang)
                                primary: !!curPort && (curPort.installed !== "" || curPort.build) && !curPort.data
                                onClicked: curPort.pick === "folder" ? portDirDlg.open() : portFileDlg.open()
                                ToolTip.text: app.tr("Vérifie tes fichiers, les prépare si besoin, et les envoie où le programme les cherche sur la carte", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                text: curPort && curPort.image ? app.tr("Changer l'image…", app.lang) : app.tr("Image…", app.lang)
                                onClicked: { portImgUrl.text = ""; portImgPop.open(); portImgUrl.forceActiveFocus() }
                                ToolTip.text: app.tr("Une image à toi pour ce jeu dans l'onglet Portages du menu (une jaquette, par exemple) : mise à la bonne taille et envoyée sur la console", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: !!curPort && curPort.id === "triforge"
                                text: app.tr("Mods…", app.lang)
                                onClicked: tfModsPop.openIt()
                                ToolTip.text: app.tr("Les mods du catalogue de Triforge (Randomizer, Link to the First…) : choisis, ils vont sur la console", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn { text: app.tr("Page du projet", app.lang); onClicked: app.openUrl(curPort.url) }
                        }
                        Dim {
                            Layout.fillWidth: true; font.pixelSize: 12
                            text: !curPort ? "" : (curPort.installed ? app.tr("Sur la console : version ", app.lang) + curPort.installed : app.tr("Pas encore sur la console", app.lang))
                                  + (curPort.data ? app.tr(" · ton jeu : ", app.lang) + curPort.data : "")
                                  + (curPort.ready ? app.tr(" · prêt : onglet Portages du menu", app.lang) : "")
                        }
                    }
                    Section {
                        visible: !curPort
                        title: app.tr("SUR LE PC : TA BIBLIOTHÈQUE", app.lang)
                        tone: "#A78BFA"
                        Flow {  // (to the next line when the window is too narrow for them all)
                            Layout.fillWidth: true
                            spacing: 10
                            Btn { visible: retroSys !== "mugen"; text: curSys && curSys.port ? app.tr("Ajouter ton disque…", app.lang) : app.tr("Ajouter des ROM…", app.lang); primary: true; onClicked: romDlg.open() }
                            Btn { visible: retroSys === "mugen"; text: app.tr("Ajouter un pack (dossier)…", app.lang); primary: true; onClicked: mugenDirDlg.open() }
                            Btn { visible: retroSys === "mugen"; text: app.tr("Pack en .zip…", app.lang); onClicked: mugenZipDlg.open() }
                            Btn {
                                text: app.tr("Jaquettes", app.lang); onClicked: app.fetchCovers(retroSys)
                                ToolTip.text: app.tr("Celles de Skraper d'abord (s'il est passé sur ce dossier), puis celles de libretro pour les jeux sans jaquette", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                primary: true
                                text: app.tr("Tout envoyer (images et manuels)", app.lang); onClicked: { app.sendAllPictures(); logOpen = true }
                                ToolTip.text: app.tr("Pour toutes les consoles qui ont des jeux : reprend ce que Skraper a fait (jaquettes, dos, tranches, supports, logos, captures, infos, et GameTDB pour la Switch), l'envoie à la console, puis les manuels. Les ROM ne sont pas renvoyées.", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                text: app.tr("Images de Skraper", app.lang); onClicked: app.scraperCovers()
                                ToolTip.text: app.tr("Reprend pour toutes les consoles ce que Skraper a mis dans la bibliothèque : boîtes (devant, dos, tranche), supports, logos, captures, et les infos de gamelist.xml", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                                text: sys && sys.appName ? verb(sys.app, sys.appName) : app.tr("Installer l'émulateur", app.lang); onClicked: app.installCore(retroSys)
                                alert: sys && sys.app ? alertOf(sys.app) : ""
                            }
                            Repeater {  // (the emulators of their own that can take this console's games: chosen in the menu's Réglages)
                                model: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i].alts; return [] }
                                delegate: Btn {
                                    required property var modelData
                                    text: verb(modelData.id, modelData.name); onClicked: { app.installApp(modelData.id); logOpen = true }
                                    alert: alertOf(modelData.id) === "update" ? "update" : ""   // (an emulator in place of another: only its updates stand out)
                                    ToolTip.text: modelData.id === "dusklight-nx2" ? app.tr("L'autre portage Switch 2 de Twilight Princess (Pyro1992) : mods, 120 Hz. Même place que Dusklight : il le remplace", app.lang)
                                              : modelData.id === "n-launcher" ? app.tr("N Launcher (Switch 2, kaiHEN), à la place de NX2 BreRun : dans le menu, − sur l'onglet Switch 2 → Lanceur", app.lang)
                                                  : modelData.name + app.tr(" (Switch 2, kaiHEN), à la place de RetroArch : dans le menu, − sur l'onglet de la console → Émulateur", app.lang)
                                    ToolTip.visible: hovered; ToolTip.delay: 400
                                }
                            }
                            Btn {
                                property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                                visible: sys !== null && (sys.alts.length > 0 || sys.app !== "")
                                text: app.tr("Installer depuis un .nro…", app.lang); onClicked: nroDlg.open()
                                ToolTip.text: app.tr("Le .nro d'un émulateur que tu as déjà (mGBA NX2 n'en publie pas sur GitHub) : mis là où le menu le cherche", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: retroSys === "vita"
                                text: app.tr("Firmware Vita", app.lang); onClicked: { app.vitaFirmware([]); logOpen = true }
                                ToolTip.text: app.tr("Télécharge sur le PC les trois fichiers du firmware chez Sony (≈ 320 Mo, une fois) et les met dans /switch/vita3k/install/ : la console reste hors ligne", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: retroSys === "vita"
                                text: app.tr("Mes .PUP…", app.lang); onClicked: firmDlg.open()
                                ToolTip.text: app.tr("Les fichiers .PUP du firmware que tu as déjà (reconnus à leur taille et leur SHA-256)", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                                visible: sys !== null && sys.bios !== ""
                                text: retroSys === "ps2" ? app.tr("BIOS PS2…", app.lang) : retroSys === "wiiu" ? app.tr("Clés Wii U (keys.txt)…", app.lang) : app.tr("BIOS (facultatif)…", app.lang); onClicked: biosDlg.open()
                            }
                            Btn { visible: retroSys === "switch"; text: app.tr("Sauvegarde Switch 1…", app.lang); onClicked: savePop.openIt() }
                            Btn {
                                visible: retroSys === "switch"; text: app.tr("Triches Switch 2…", app.lang); onClicked: cheatPop.openIt()
                                ToolTip.text: app.tr("Les codes de triche faits dans NX2 BreRun (triches) : lus sur la console, renommés, changés ou supprimés ici, puis remis sur la Switch 2", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: retroSys === "switch"; text: app.tr("Base GameTDB…", app.lang); onClicked: gametdbDlg.open()
                                ToolTip.visible: hovered; ToolTip.delay: 400
                                ToolTip.text: app.tr("Si GameTDB refuse le téléchargement de l'app : télécharge switchtdb.zip avec ton navigateur (www.gametdb.com → Switch → Downloads) et choisis-le ici", app.lang)
                            }
                            Btn { text: app.tr("Vérifier les émulateurs", app.lang); onClicked: { app.checkEmulators(); logOpen = true } }
                            Btn { text: app.tr("Dossier", app.lang); onClicked: app.openRomFolder(retroSys) }
                            Item { Layout.fillWidth: true }
                            // the console's picture in the menu's column: RetroArch's icon, or one of the player's (the Switch's dumps:
                            // two tabs in the menu, Switch and Switch 2, each its own)
                            Repeater {
                                model: retroSys === "switch" ? [{id: "switch", name: app.tr("de la Switch", app.lang)}, {id: "switch2", name: app.tr("de la Switch 2", app.lang)}]
                                       : curSys && curSys.port ? [{id: retroSys, name: app.tr("de l'onglet Portages", app.lang)}]
                                                             : [{id: retroSys, name: app.tr("de la console", app.lang)}]
                                delegate: RowLayout {
                                    required property var modelData
                                    spacing: 8
                                    Image {
                                        source: { app.games; return app.consolePicture(modelData.id) }
                                        visible: source != ""
                                        cache: false
                                        Layout.preferredHeight: 40
                                        Layout.preferredWidth: 52
                                        fillMode: Image.PreserveAspectFit
                                        smooth: true; mipmap: true
                                    }
                                    Btn {
                                        text: app.tr("Image ", app.lang) + modelData.name + "…"
                                        onClicked: { consolePicDlg.target = modelData.id; consolePicDlg.open() }
                                        ToolTip.text: app.tr("Son image dans la colonne du menu de la Switch (celle de Retro Switch au départ). Clic droit : remettre celle de Retro Switch", app.lang)
                                        ToolTip.visible: hovered; ToolTip.delay: 400
                                        MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: app.setConsolePicture(modelData.id, "") }
                                    }
                                    // its background behind the games (Retro Switch's at first, or the player's)
                                    Image {
                                        source: { app.games; return app.background(modelData.id) }
                                        visible: source != ""
                                        cache: false
                                        Layout.preferredHeight: 40
                                        Layout.preferredWidth: 71
                                        fillMode: Image.PreserveAspectCrop
                                        smooth: true; mipmap: true
                                    }
                                    Btn {
                                        text: app.tr("Fond d'écran…", app.lang)
                                        onClicked: { bgDlg.target = modelData.id; bgDlg.open() }
                                        ToolTip.text: app.tr("L'image derrière les jeux de cet onglet dans le menu (1280×720, recadrée ; celle de Retro Switch au départ). Clic droit : remettre celle de Retro Switch", app.lang)
                                        ToolTip.visible: hovered; ToolTip.delay: 400
                                        MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: app.setBackground(modelData.id, "") }
                                    }
                                }
                            }
                        }
                        Dim {
                            Layout.fillWidth: true
                            font.pixelSize: 12
                            property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                            text: sys && sys.port ? (app.tr("Ton disque : ", app.lang) + sys.discName + app.tr(", en ", app.lang) + sys.exts + app.tr(" (un autre jeu va dans sa console, lu dedans) · le portage : ", app.lang) + sys.appName +
                                         app.tr(", sur Switch 2 avec kaiHEN : « Installer ", app.lang) + sys.appName + app.tr(" » le met sur la carte (ou l'autre version, Dusklight NX2, à sa place) · sur la console : ", app.lang) + sys.card +
                                         app.tr(" (à côté du portage) · le menu Retro Switch, onglet Portages, le lance sur ton disque · son premier démarrage prépare ses shaders (environ 18 minutes, une fois)", app.lang))
                                : sys && sys.app === "brerun" ? (app.tr("Tes dumps ", app.lang) + sys.exts + app.tr(" (et les parties .001, .002… de 7-Zip) · lancés par NX2 BreRun, sur Switch 2 avec kaiHEN : « Installer NX2 BreRun » le met sur la carte · sur la console : ", app.lang) + sys.card +
                                         app.tr(" · « Jaquettes » : les boîtes de GameTDB (devant, dos, tranche, et ses infos), sinon les images de l'eShop (titledb), trouvées par le nom ou le title id [0100…] du fichier · l'onglet Switch du menu Retro Switch ouvre BreRun, où tu choisis le jeu · gros fichiers : la carte dans le PC (connexion SD) va le plus vite", app.lang))
                                : sys && sys.app === "sw2ps2" ? (app.tr("Fichiers ", app.lang) + sys.exts + app.tr(" (et les .iso découpés en .001, .002…) · émulateur : SW2PS2, programme à part, sur Switch 2 avec kaiHEN : « Installer SW2PS2 » le met dans /switch/sw2ps2/ · ", app.lang) +
                                         app.tr("ton BIOS PS2 (un dump de ta console) : « BIOS… », il va dans /bios/ps2/ · sur la console : ", app.lang) + sys.card + app.tr(" · le menu Retro Switch lance le jeu choisi directement · gros fichiers : la carte dans le PC (connexion SD) va le plus vite", app.lang))
                                : sys && sys.app === "ppsspp" ? (app.tr("Fichiers ", app.lang) + sys.exts + app.tr(" · émulateur : PPSSPP, programme à part (ppsspp-nx : ", app.lang) +
                                         (app.settings.a_target === "switch2" ? app.tr("PPSSPP-NX2 pour Switch 2", app.lang) : app.tr("PPSSPP pour Switch", app.lang)) +
                                         app.tr(") : « Installer PPSSPP » le met dans /switch/ppsspp-nx/ · sur la console : ", app.lang) + sys.card +
                                         app.tr(" (sa propre bibliothèque) · aucun BIOS à fournir · le menu Retro Switch lance le jeu choisi directement · un .iso de PS2 donné ici va dans PlayStation 2 (lu dedans)", app.lang))
                                : sys && sys.app === "vita3k" ? (app.tr("Paquets ", app.lang) + sys.exts + app.tr(" · émulateur : Vita3K, programme à part (Vita3K-nx) : « Installer Vita3K » le met dans /switch/vita3k/ · ", app.lang) +
                                         app.tr("« Firmware Vita » met le firmware de Sony sur la carte (à installer une fois dans Vita3K : Firmware → fichiers locaux) · ", app.lang) +
                                         app.tr("les paquets vont dans ", app.lang) + sys.card + app.tr(" : dans Vita3K, Fichiers → ce dossier → le jeu → Installer · ", app.lang) +
                                         app.tr("ensuite le menu Retro Switch montre les jeux installés et les lance directement · un .pkg demande aussi sa licence (zRIF), un .vpk non", app.lang))
                                : sys && sys.app === "dolphin" ? (app.tr("Fichiers ", app.lang) + sys.exts + app.tr(" · émulateur : Dolphin, programme à part (", app.lang) +
                                         (app.settings.a_target === "switch2" ? app.tr("dolphin-nx2 pour Switch 2, avec kaiHEN", app.lang) : app.tr("dolphin-nx pour Switch, ou dolphin-nx2 pour une carte de Switch 2", app.lang)) +
                                         app.tr(") : « Installer Dolphin » le met dans /switch/dolphin/ · sur la console : ", app.lang) + sys.card +
                                         app.tr(" · le menu Retro Switch lance le jeu choisi directement · bien plus fluide sur Switch 2 · gros fichiers : la carte dans le PC (connexion SD) va le plus vite", app.lang))
                                : sys ? (app.tr("Fichiers ", app.lang) + sys.exts + app.tr(" · émulateur : ", app.lang) + sys.core +
                                         (app.settings.a_target === "switch2" ? app.tr(" (RetroArch pour Switch 2, retroarch-s2)", app.lang) : app.tr(" (RetroArch, téléchargé chez libretro)", app.lang)) +
                                         (sys.heavy && app.settings.a_target !== "switch2" ? app.tr(" · console exigeante : bien plus fluide sur Switch 2", app.lang) : "") +
                                         app.tr(" · sur la console : ", app.lang) + sys.card +
                                         (retroSys === "psx" ? app.tr(" · un jeu sur plusieurs CD (« (Disc 1) », « (Disc 2) »…) devient une seule entrée ; un .cue amène ses .bin", app.lang) : "")) : ""
                        }
                    }
                    Section {
                        visible: !curPort
                        title: app.tr("SUR LA CONSOLE", app.lang)
                        tone: "#3DDC84"
                        // the card: what it holds of these games, and what to send (all, or the games ticked)
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            property var info: { app.games; romGrid.stamp; return app.cardInfo(retroSys) }
                            Btn {
                                text: app.tr("Voir ce qui est sur la console", app.lang)
                                onClicked: app.checkCard(retroSys)
                                ToolTip.text: app.tr("Lit la carte par la connexion choisie (USB avec Retro Switch ou NS2xUSBDirect, FTP, ou la carte dans le PC) et marque les jeux déjà dessus", app.lang)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Dim {
                                height: 36; verticalAlignment: Text.AlignVCenter
                                font.pixelSize: 12
                                color: parent.info.error ? c.warn : c.dim
                                text: parent.info.error ? (app.tr("Carte illisible : ", app.lang) + parent.info.error)
                                    : parent.info.checked ? ("✓ " + parent.info.ok + app.tr(" sur ", app.lang) + (romGrid.count - (parent.info.only || 0)) + app.tr(" déjà sur la console", app.lang) + (parent.info.other ? " · " + parent.info.other + app.tr(" à renvoyer (incomplet ou différent)", app.lang) : "") + (parent.info.only ? " · " + parent.info.only + app.tr(" sur la console seulement", app.lang) : "") + app.tr(" · vu à ", app.lang) + parent.info.when)
                                    : app.tr("Pas encore regardé", app.lang)
                            }
                            Item { Layout.fillWidth: true }
                            Text { text: app.tr("Cocher :", app.lang); color: c.dim; font.pixelSize: 12; height: 34; verticalAlignment: Text.AlignVCenter }
                            Btn { text: app.tr("Absents", app.lang); implicitHeight: 32; enabled: parent.info.checked; onClicked: pickWhere(romGrid.model, function (r) { return r.onCard !== "ok" && r.onCard !== "only" && r.onCard !== "usb" }) }
                            Btn { text: app.tr("Tous", app.lang); implicitHeight: 32; onClicked: pickWhere(romGrid.model, function (r) { return r.onCard !== "only" }) }
                            Btn { text: app.tr("Aucun", app.lang); implicitHeight: 32; enabled: pickedCount > 0; onClicked: pickWhere([], function (r) { return false }) }
                            Btn {
                                primary: pickedCount > 0
                                enabled: pickedCount > 0
                                text: app.tr("Envoyer la sélection (", app.lang) + pickedCount + ")"
                                onClicked: { app.sendSomeRoms(retroSys, Object.keys(picked)); pickWhere([], function (r) { return false }) }
                            }
                            Btn { text: app.tr("Envoyer tout", app.lang); onClicked: app.sendRoms(retroSys) }
                            Btn { text: app.tr("Envoyer les jaquettes", app.lang); onClicked: app.sendCovers(retroSys) }
                            Btn {
                                text: app.tr("Envoyer les manuels", app.lang); onClicked: app.sendManuals(retroSys)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                                ToolTip.text: app.tr("Les manuels que Skraper a mis dans la bibliothèque (media/manual/, PDF) : l'app en fait des pages, lisibles sur la console (X sur un jeu, puis Manuel)", app.lang)
                            }
                        }
                    }
                    Item { height: 2 }
                    GridView {
                        id: romGrid
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.leftMargin: 36
                        Layout.rightMargin: 20
                        clip: true
                        cellWidth: 190
                        cellHeight: 250
                        property int stamp: 0
                        model: { app.games; stamp; return app.roms(retroSys) }
                        Connections { target: app; function onChanged() { romGrid.stamp++ } function onSwitchModsChanged() { romGrid.stamp++ } }
                        delegate: Item {
                            required property var modelData
                            width: 190; height: 250
                            Rectangle {
                                anchors.fill: parent
                                anchors.margins: 8
                                radius: 12
                                color: picked[modelData.file] ? c.card2 : c.card
                                border.color: picked[modelData.file] ? c.accent : rm.containsMouse ? c.accent : c.line
                                border.width: picked[modelData.file] ? 2 : 1
                                Image {
                                    id: cover
                                    anchors.top: parent.top; anchors.topMargin: 10
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    width: parent.width - 20; height: 160
                                    fillMode: Image.PreserveAspectFit
                                    source: modelData.cover
                                    asynchronous: true
                                    cache: false  // (a cover replaced under the same name, the new one shown at once)
                                }
                                Text {
                                    visible: !modelData.cover
                                    anchors.centerIn: cover
                                    text: retroSys.toUpperCase(); color: c.dim; font.pixelSize: 30; font.weight: Font.DemiBold
                                }
                                Text {
                                    anchors.top: cover.bottom; anchors.topMargin: 8
                                    width: parent.width - 16; x: 8
                                    text: modelData.title; color: c.text; font.pixelSize: 13
                                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                                    horizontalAlignment: Text.AlignHCenter
                                }
                                Text {
                                    anchors.bottom: parent.bottom; anchors.bottomMargin: 6; anchors.horizontalCenter: parent.horizontalCenter
                                    text: modelData.onCard === "ok" ? app.tr("✓ sur la console · ", app.lang) + modelData.sizeText : modelData.onCard === "usb" ? app.tr("✓ sur l'USB de la console · ", app.lang) + modelData.sizeText : modelData.onCard === "other" ? app.tr("⚠ à renvoyer · ", app.lang) + modelData.sizeText
                                          : modelData.onCard === "only" ? app.tr("▣ sur la console seulement · ", app.lang) + modelData.sizeText : modelData.sizeText
                                    color: modelData.onCard === "ok" || modelData.onCard === "usb" ? c.ok : modelData.onCard === "other" ? c.warn : modelData.onCard === "only" ? c.accent : c.dim; font.pixelSize: 11
                                }
                                MouseArea { id: rm; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.RightButton; onClicked: romMenu.popup() }
                                // a Switch game's mods (NX2 BreRun): how many, and the button that opens them
                                Rectangle {
                                    z: 2
                                    visible: retroSys === "switch" && (rm.containsMouse || modelData.mods > 0)
                                    anchors.left: parent.left; anchors.leftMargin: 6
                                    anchors.bottom: cover.bottom
                                    width: mt.implicitWidth + 18; height: 24; radius: 12
                                    color: modelData.mods > 0 ? c.accent : c.card2; border.color: c.line
                                    Text { id: mt; anchors.centerIn: parent; text: modelData.mods > 0 ? modelData.mods + (modelData.mods > 1 ? app.tr(" mods", app.lang) : app.tr(" mod", app.lang)) : app.tr("Mods…", app.lang)
                                           color: modelData.mods > 0 ? c.bg : c.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: swModPop.openFor(modelData) }
                                }
                                Rectangle {
                                    z: 2
                                    visible: rm.containsMouse
                                    width: 26; height: 26; radius: 13; color: c.card2
                                    anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
                                    Text { anchors.centerIn: parent; text: "✕"; color: c.dim; font.pixelSize: 12 }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: removePop.openFor(modelData) }
                                }
                                // its tick: sent with « Envoyer la sélection »
                                Rectangle {
                                    z: 3
                                    width: 26; height: 26; radius: 7
                                    anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 6
                                    visible: modelData.onCard !== "only" && (picked[modelData.file] || rm.containsMouse || pickedCount > 0)
                                    color: picked[modelData.file] ? c.accent : c.card2
                                    border.color: picked[modelData.file] ? c.accent : c.line
                                    Text { anchors.centerIn: parent; visible: !!picked[modelData.file]; text: "✓"; color: c.bg; font.pixelSize: 15; font.weight: Font.Bold }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: togglePick(modelData.file) }
                                }
                                Menu {
                                    id: romMenu
                                    MenuItem { visible: modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: picked[modelData.file] ? app.tr("Décocher", app.lang) : app.tr("Cocher pour l'envoi", app.lang); onTriggered: togglePick(modelData.file) }
                                    MenuItem { visible: modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: app.tr("Envoyer ce jeu seulement", app.lang); onTriggered: app.sendSomeRoms(retroSys, [modelData.file]) }
                                    MenuItem { visible: modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: app.tr("Choisir la jaquette…", app.lang); onTriggered: coverPop.openFor(modelData) }
                                    MenuItem { visible: retroSys === "switch" && modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: app.tr("Mods…", app.lang); onTriggered: swModPop.openFor(modelData) }
                                    MenuItem { visible: modelData.onCard === "only"; height: visible ? implicitHeight : 0; text: app.tr("Copier sur le PC", app.lang); onTriggered: app.copyFromCard(retroSys, modelData.file) }
                                    MenuItem { text: modelData.onCard === "only" ? app.tr("Supprimer de la console…", app.lang) : app.tr("Supprimer (PC et console)…", app.lang); onTriggered: removePop.openFor(modelData) }
                                }
                                // a click on the box: its cover chosen by hand
                                MouseArea {
                                    anchors.fill: cover; cursorShape: Qt.PointingHandCursor
                                    onClicked: coverPop.openFor(modelData)
                                }
                                Rectangle {
                                    visible: !modelData.cover && rm.containsMouse
                                    anchors.bottom: cover.bottom; anchors.horizontalCenter: cover.horizontalCenter
                                    width: ct.implicitWidth + 16; height: 22; radius: 11; color: c.card2
                                    Text { id: ct; anchors.centerIn: parent; text: app.tr("Choisir la jaquette", app.lang); color: c.accent; font.pixelSize: 11 }
                                }
                            }
                        }
                        Dim {
                            anchors.centerIn: parent
                            visible: romGrid.count === 0
                            horizontalAlignment: Text.AlignHCenter
                            text: curSys && curSys.port ? app.tr("Pas encore ton disque : il faut ", app.lang) + curSys.discName + app.tr(".\n« Ajouter ton disque… » le copie dans ta bibliothèque ; « Envoyer tout » le met sur la carte, à côté du portage.", app.lang)
                                  : app.tr("Aucune ROM pour cette console.\n« Ajouter des ROM… » les copie dans ta bibliothèque ; « Envoyer tout » les met sur la carte.", app.lang)
                        }
                    }
                }

                // ---------------------------------------------------------------- the Ocarina of Time randomizer
                RowLayout {
                    id: randoPage
                    property var rv: app.rando
                    spacing: 0
                    // its options, group by group, those that apply now
                    Flickable {
                        id: randoFlick
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        contentHeight: rCol.implicitHeight + 64
                        clip: true
                        ScrollBar.vertical: ScrollBar {}
                        Connections {  // (the options drawn again after a change: the page stays where it was)
                            target: app
                            function onRandoChanged() { var y = randoFlick.contentY; Qt.callLater(function () { randoFlick.contentY = Math.min(y, Math.max(0, randoFlick.contentHeight - randoFlick.height)) }) }
                        }
                        ColumnLayout {
                            id: rCol
                            x: 36; y: 28
                            width: parent.width - 72
                            spacing: 14
                            Heading { text: app.tr("Randomizer Ocarina of Time", app.lang) }
                            Dim {
                                Layout.fillWidth: true
                                text: app.tr("Le remake Switch 2 avec ses objets mélangés selon tes options. OOTRR (github.com/ootrando/ootrr) fait la seed et son mod à partir de ton .nup ; Retro Switch met le mod sur la console à la place de l'ancien, et garde chaque seed sur ce PC pour la remettre plus tard.", app.lang)
                            }
                            Card {
                                visible: !randoPage.rv.ready
                                Layout.fillWidth: true
                                implicitHeight: ldCol.implicitHeight + 36
                                ColumnLayout {
                                    id: ldCol
                                    x: 20; y: 18; width: parent.width - 40
                                    spacing: 10
                                    Text {
                                        text: randoPage.rv.loading ? app.tr("Chargement d'OOTRR et de ses options…", app.lang) : randoPage.rv.error ? app.tr("OOTRR n'a pas pu être chargé", app.lang) : app.tr("Les options d'OOTRR ne sont pas encore chargées", app.lang)
                                        color: randoPage.rv.error && !randoPage.rv.loading ? c.warn : c.text; font.pixelSize: 16; font.weight: Font.DemiBold
                                    }
                                    Dim {
                                        Layout.fillWidth: true
                                        text: randoPage.rv.loading ? app.tr("La première fois, OOTRR est téléchargé depuis sa page GitHub et vérifié (SHA-256) : il faut Internet sur le PC, pas sur la console.", app.lang)
                                                                   : (randoPage.rv.error || "")
                                    }
                                    Btn { visible: !randoPage.rv.loading; text: app.tr("Charger les options", app.lang); primary: true; onClicked: app.randoLoad(true) }
                                }
                            }
                            // OOTRR's release, or its nightly build (what comes next, keyrings for one: less tested)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Text { text: app.tr("Version d'OOTRR", app.lang); color: c.text; font.pixelSize: 14 }
                                Pill { label: app.tr("Stable", app.lang); on: !randoPage.rv.nightly; enabled: !randoPage.rv.loading; onClicked: app.randoNightly(false) }
                                Pill { label: app.tr("Nightly", app.lang); on: !!randoPage.rv.nightly; enabled: !randoPage.rv.loading; onClicked: app.randoNightly(true) }
                                Dim {
                                    Layout.fillWidth: true
                                    text: (randoPage.rv.version ? randoPage.rv.version + " · " : "") + (randoPage.rv.nightly
                                          ? app.tr("la version de développement : les nouveautés (trousseaux de clés…), moins testées. Une seed se refait avec la même version.", app.lang)
                                          : app.tr("la dernière version publiée d'OOTRR.", app.lang))
                                }
                            }
                            Text { visible: randoPage.rv.ready; text: app.tr("Préréglages", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                            Flow {
                                visible: randoPage.rv.ready
                                Layout.fillWidth: true
                                spacing: 10
                                Repeater {
                                    model: randoPage.rv.presets || []
                                    delegate: Pill {
                                        required property var modelData
                                        label: (modelData.mine ? "★ " : "") + modelData.name
                                        on: randoPage.rv.preset === modelData.id
                                        onClicked: app.randoPreset(modelData.id)
                                        ToolTip.text: modelData.tip
                                        ToolTip.visible: hovered && modelData.tip !== ""
                                        ToolTip.delay: 300
                                    }
                                }
                            }
                            Dim {
                                visible: randoPage.rv.ready && text !== ""
                                Layout.fillWidth: true
                                font.pixelSize: 13
                                text: {
                                    var ps = randoPage.rv.presets || []
                                    for (var i = 0; i < ps.length; i++) if (ps[i].id === randoPage.rv.preset) return ps[i].tip
                                    return randoPage.rv.preset === "" ? app.tr("Réglages importés d'un code.", app.lang) : ""
                                }
                            }
                            RowLayout {
                                visible: randoPage.rv.ready
                                Layout.fillWidth: true
                                spacing: 8
                                TextField {
                                    id: presetName
                                    Layout.preferredWidth: 260
                                    color: c.text; font.pixelSize: 13
                                    placeholderText: app.tr("Nom de mon préréglage", app.lang); placeholderTextColor: c.dim
                                    text: (randoPage.rv.preset || "").indexOf("perso:") === 0 ? randoPage.rv.preset.substring(6) : ""
                                    background: Rectangle { radius: 10; color: c.bg; border.color: presetName.activeFocus ? c.accent : c.line }
                                    onAccepted: app.randoSavePreset(text)
                                }
                                Btn { text: app.tr("Enregistrer mes réglages", app.lang); enabled: presetName.text.trim() !== ""; onClicked: app.randoSavePreset(presetName.text) }
                                Btn {
                                    visible: (randoPage.rv.preset || "").indexOf("perso:") === 0
                                    text: app.tr("Supprimer ce préréglage", app.lang)
                                    onClicked: app.randoDeletePreset(randoPage.rv.preset)
                                }
                            }
                            Toggle {
                                visible: randoPage.rv.ready
                                label: app.tr("Montrer aussi les options avancées", app.lang)
                                on: !!randoPage.rv.niche
                                onClicked: app.randoOption("niche", !randoPage.rv.niche)
                            }
                            Repeater {
                                model: randoPage.rv.groups || []
                                delegate: Card {
                                    id: grp
                                    required property var modelData
                                    Layout.fillWidth: true
                                    implicitHeight: gCol.implicitHeight + 36
                                    ColumnLayout {
                                        id: gCol
                                        x: 20; y: 18; width: parent.width - 40
                                        spacing: 16
                                        ColumnLayout {
                                            spacing: 2
                                            Layout.fillWidth: true
                                            Text { text: grp.modelData.label; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                                            Dim { visible: grp.modelData.tip !== ""; text: grp.modelData.tip; Layout.fillWidth: true; font.pixelSize: 13 }
                                        }
                                        Repeater {
                                            model: grp.modelData.settings
                                            delegate: ColumnLayout {
                                                id: opt
                                                required property var modelData
                                                Layout.fillWidth: true
                                                spacing: 6
                                                RowLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 12
                                                    Text { text: opt.modelData.label; color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                                                    Toggle {
                                                        visible: opt.modelData.kind === "toggle"
                                                        label: opt.modelData.value ? app.tr("Oui", app.lang) : app.tr("Non", app.lang)
                                                        on: opt.modelData.value === true
                                                        onClicked: app.randoSet(opt.modelData.id, !opt.modelData.value)
                                                    }
                                                    SpinBox {
                                                        id: num
                                                        visible: opt.modelData.kind === "number"
                                                        from: opt.modelData.min !== undefined && opt.modelData.min !== null ? opt.modelData.min : 0
                                                        to: opt.modelData.max !== undefined && opt.modelData.max !== null ? opt.modelData.max : 100
                                                        stepSize: opt.modelData.step || 1
                                                        value: opt.modelData.kind === "number" ? opt.modelData.value : 0
                                                        editable: true
                                                        implicitWidth: 170
                                                        implicitHeight: 36
                                                        textFromValue: function (v, locale) {
                                                            if (v === from && opt.modelData.min_label) return opt.modelData.min_label
                                                            return opt.modelData.times ? Number(v / opt.modelData.times).toLocaleString(Qt.locale(app.tr("fr_FR", app.lang)), "f", v % opt.modelData.times ? 2 : 0) + app.tr(" ×", app.lang) : String(v)
                                                        }
                                                        valueFromText: function (text, locale) {
                                                            if (opt.modelData.min_label && text === opt.modelData.min_label) return from
                                                            var x = Number(String(text).replace(app.tr("×", app.lang), "").replace(",", ".").trim())
                                                            return isNaN(x) ? value : Math.round(opt.modelData.times ? x * opt.modelData.times : x)
                                                        }
                                                        onValueModified: app.randoSet(opt.modelData.id, value)
                                                        contentItem: TextInput {
                                                            text: num.displayText
                                                            color: c.text; font.pixelSize: 14
                                                            horizontalAlignment: Qt.AlignHCenter; verticalAlignment: Qt.AlignVCenter
                                                            readOnly: !num.editable; validator: num.validator
                                                            inputMethodHints: Qt.ImhFormattedNumbersOnly
                                                        }
                                                        background: Rectangle { radius: 10; color: c.bg; border.color: c.line }
                                                        up.indicator: Rectangle {
                                                            x: num.width - width; height: num.height; implicitWidth: 36; implicitHeight: 36; radius: 10
                                                            color: num.up.pressed ? c.line : c.card2
                                                            Text { anchors.centerIn: parent; text: "+"; color: c.text; font.pixelSize: 18 }
                                                        }
                                                        down.indicator: Rectangle {
                                                            height: num.height; implicitWidth: 36; implicitHeight: 36; radius: 10
                                                            color: num.down.pressed ? c.line : c.card2
                                                            Text { anchors.centerIn: parent; text: "−"; color: c.text; font.pixelSize: 18 }
                                                        }
                                                    }
                                                }
                                                Dim { visible: !!opt.modelData.tip; text: opt.modelData.tip || ""; Layout.fillWidth: true; font.pixelSize: 12 }
                                                Text { visible: !!opt.modelData.warn; text: opt.modelData.warn || ""; color: c.warn; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                                Flow {
                                                    visible: opt.modelData.kind === "choice" || opt.modelData.kind === "multi"
                                                    Layout.fillWidth: true
                                                    spacing: 8
                                                    Repeater {
                                                        model: opt.modelData.choices || []
                                                        delegate: Pill {
                                                            required property var modelData
                                                            label: (opt.modelData.kind === "multi" ? (modelData.on ? "✓ " : "") : "") + modelData.label
                                                            on: modelData.on
                                                            opacity: modelData.ok || modelData.on ? 1 : 0.4
                                                            implicitHeight: 32
                                                            onClicked: if (modelData.ok || modelData.on) { if (opt.modelData.kind === "choice") app.randoSet(opt.modelData.id, modelData.id); else app.randoTick(opt.modelData.id, modelData.id) }
                                                            ToolTip.text: modelData.ok ? modelData.tip : (app.tr("Pas possible : ", app.lang) + modelData.why)
                                                            ToolTip.visible: hovered && ToolTip.text !== ""
                                                            ToolTip.delay: 300
                                                        }
                                                    }
                                                }
                                                TextArea {
                                                    visible: opt.modelData.kind === "list"
                                                    Layout.fillWidth: true
                                                    Layout.preferredHeight: 90
                                                    text: opt.modelData.text || ""
                                                    placeholderText: app.tr("Un emplacement par ligne, avec le nom qu'OOTRR lui donne (ex. KF Midos Top Left Chest)", app.lang)
                                                    placeholderTextColor: c.dim
                                                    color: c.text; font.pixelSize: 13; wrapMode: TextEdit.NoWrap
                                                    background: Rectangle { radius: 10; color: c.bg; border.color: c.line }
                                                    onEditingFinished: app.randoSet(opt.modelData.id, text)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            // Link's colors and the title line (OOTRR's cosmetics, made into the mod)
                            Card {
                                id: looks
                                visible: randoPage.rv.ready
                                Layout.fillWidth: true
                                implicitHeight: lkCol.implicitHeight + 36
                                property var cos: randoPage.rv.cosmetics || { colors: "off", parts: {}, title_logo: true }
                                property var parts: randoPage.rv.colorParts || []
                                property bool detail: false
                                property string picking: ""
                                function groups() {
                                    var seen = [], out = []
                                    for (var i = 0; i < parts.length; i++) if (seen.indexOf(parts[i].group) < 0) { seen.push(parts[i].group); out.push(parts[i].group) }
                                    return out
                                }
                                ColorDialog {
                                    id: colorDlg
                                    title: app.tr("Couleur", app.lang)
                                    onAccepted: app.randoPartColor(looks.picking, "" + selectedColor.toString().substring(0, 7))
                                }
                                ColumnLayout {
                                    id: lkCol
                                    x: 20; y: 18; width: parent.width - 40
                                    spacing: 14
                                    ColumnLayout {
                                        spacing: 2
                                        Layout.fillWidth: true
                                        Text { text: app.tr("Apparence de Link", app.lang); color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                                        Dim { Layout.fillWidth: true; font.pixelSize: 13; text: app.tr("Les couleurs des tuniques, de l'équipement, des cheveux, de Navi… sont mises dans le mod. Elles ne changent pas la seed : « Couleurs » sur une seed refait son mod avec celles d'ici.", app.lang) }
                                    }
                                    Flow {
                                        Layout.fillWidth: true
                                        spacing: 8
                                        Repeater {
                                            model: [{ k: "off", t: app.tr("Couleurs d'origine", app.lang) }, { k: "random", t: app.tr("Tout au hasard", app.lang) }, { k: "shared", t: app.tr("Une teinte au hasard", app.lang) }, { k: "custom", t: app.tr("Je choisis", app.lang) }]
                                            delegate: Pill { required property var modelData; label: modelData.t; on: looks.cos.colors === modelData.k; implicitHeight: 32; onClicked: app.randoColors(modelData.k) }
                                        }
                                    }
                                    Dim {
                                        Layout.fillWidth: true; font.pixelSize: 12
                                        text: looks.cos.colors === "off" ? app.tr("Link garde ses couleurs.", app.lang) :
                                              looks.cos.colors === "random" ? app.tr("Chaque partie prend une couleur au hasard, sauf celles choisies ci-dessous.", app.lang) :
                                              looks.cos.colors === "shared" ? app.tr("Une teinte au hasard, chaque partie dans une nuance d'elle, sauf celles choisies ci-dessous.", app.lang) :
                                              app.tr("Seules les parties choisies ci-dessous changent.", app.lang)
                                    }
                                    Dim { visible: looks.cos.colors !== "off" && looks.parts.length === 0; Layout.fillWidth: true; color: c.warn; text: app.tr("Cette version d'OOTRR ne donne pas la liste des parties : « Recharger » les options.", app.lang) }
                                    Toggle { visible: looks.cos.colors !== "off" && looks.parts.length > 0; label: app.tr("Montrer le détail (tissage, cordons, bordures…)", app.lang); on: looks.detail; onClicked: looks.detail = !looks.detail }
                                    Repeater {
                                        model: looks.cos.colors !== "off" ? looks.groups() : []
                                        delegate: ColumnLayout {
                                            id: cg
                                            required property var modelData
                                            Layout.fillWidth: true
                                            spacing: 6
                                            Text { text: cg.modelData; color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                                            Flow {
                                                Layout.fillWidth: true
                                                spacing: 8
                                                Repeater {
                                                    model: looks.parts.filter(function (p) { return p.group === cg.modelData && (looks.detail || !p.parent) })
                                                    delegate: Rectangle {
                                                        id: sw
                                                        required property var modelData
                                                        property string val: looks.cos.parts[modelData.id] || ""
                                                        width: swRow.implicitWidth + 20; height: 34; radius: 17
                                                        color: c.card2; border.color: val ? c.accent : c.line
                                                        Row {
                                                            id: swRow
                                                            anchors.centerIn: parent
                                                            spacing: 8
                                                            Rectangle {
                                                                width: 18; height: 18; radius: 9; anchors.verticalCenter: parent.verticalCenter
                                                                color: sw.val.charAt(0) === "#" ? sw.val : "transparent"
                                                                border.color: c.dim
                                                                Text { visible: sw.val.charAt(0) !== "#"; anchors.centerIn: parent; text: sw.val === "random" ? "?" : sw.val === "original" ? "=" : "·"; color: c.dim; font.pixelSize: 11 }
                                                            }
                                                            Text { text: sw.modelData.label; color: c.text; font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter }
                                                        }
                                                        MouseArea {
                                                            anchors.fill: parent
                                                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                                                            onClicked: function (m) {
                                                                if (m.button === Qt.RightButton) { partMenu.part = sw.modelData.id; partMenu.popup() }
                                                                else { looks.picking = sw.modelData.id; if (sw.val.charAt(0) === "#") colorDlg.selectedColor = sw.val; colorDlg.open() }
                                                            }
                                                        }
                                                        ToolTip.text: app.tr("Clic : choisir la couleur · clic droit : d'origine, au hasard, ou comme le reste", app.lang)
                                                        ToolTip.visible: swHover.hovered; ToolTip.delay: 500
                                                        HoverHandler { id: swHover }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    Menu {
                                        id: partMenu
                                        property string part: ""
                                        MenuItem { text: app.tr("Choisir une couleur…", app.lang); onTriggered: { looks.picking = partMenu.part; colorDlg.open() } }
                                        MenuItem { text: app.tr("Garder la couleur d'origine", app.lang); onTriggered: app.randoPartColor(partMenu.part, "original") }
                                        MenuItem { text: app.tr("Au hasard", app.lang); onTriggered: app.randoPartColor(partMenu.part, "random") }
                                        MenuItem { text: app.tr("Comme le reste (pas de choix)", app.lang); onTriggered: app.randoPartColor(partMenu.part, "") }
                                    }
                                    Btn { visible: looks.cos.colors !== "off" && Object.keys(looks.cos.parts || {}).length > 0; text: app.tr("Effacer mes choix de couleurs", app.lang); onClicked: app.randoClearColors() }
                                    Toggle { label: app.tr("Ligne « Randomizer » sous le logo du titre (pour voir que le mod est chargé)", app.lang); on: looks.cos.title_logo !== false; onClicked: app.randoTitleLogo(looks.cos.title_logo === false) }
                                }
                            }
                            Dim {
                                visible: randoPage.rv.ready && randoPage.rv.english > 0
                                Layout.fillWidth: true; font.pixelSize: 12
                                text: randoPage.rv.english + app.tr(" texte(s) d'une version plus récente d'OOTRR restent en anglais.", app.lang)
                            }
                        }
                    }
                    // the seed made and sent, the seeds kept
                    Rectangle {
                        Layout.preferredWidth: 390
                        Layout.fillHeight: true
                        color: c.side
                        Flickable {
                            anchors.fill: parent
                            contentHeight: aCol.implicitHeight + 48
                            clip: true
                            ScrollBar.vertical: ScrollBar {}
                            ColumnLayout {
                                id: aCol
                                x: 20; y: 24
                                width: parent.width - 40
                                spacing: 12
                                Text { text: app.tr("Le jeu", app.lang); color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 12
                                    color: randoPage.rv.game ? c.ok : c.warn
                                    text: randoPage.rv.game ? ("✓ " + randoPage.rv.game.split(/[\\/]/).pop() + (randoPage.rv.update ? app.tr("\n+ ", app.lang) + randoPage.rv.update.split(/[\\/]/).pop() : ""))
                                                            : (randoPage.rv.gameError || "")
                                }
                                Btn { text: app.tr("Choisir le .nup du jeu…", app.lang); onClicked: ootDlg.open() }
                                Rectangle { Layout.fillWidth: true; height: 1; color: c.line }
                                Text { text: app.tr("Nouvelle seed", app.lang); color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Text { text: app.tr("Texte de la seed (vide : au hasard)", app.lang); color: c.dim; font.pixelSize: 12 }
                                TextField {
                                    Layout.fillWidth: true
                                    text: randoPage.rv.seed || ""
                                    color: c.text; font.pixelSize: 14
                                    placeholderText: app.tr("au hasard", app.lang); placeholderTextColor: c.dim
                                    background: Rectangle { radius: 10; color: c.bg; border.color: parent.activeFocus ? c.accent : c.line }
                                    onEditingFinished: app.randoOption("seed", text)
                                }
                                Toggle { label: app.tr("Garder la solution (spoiler) sur ce PC", app.lang); on: !!randoPage.rv.spoiler; onClicked: app.randoOption("spoiler", !randoPage.rv.spoiler) }
                                Toggle { label: app.tr("Seed de course (pas de solution)", app.lang); on: !!randoPage.rv.race; onClicked: app.randoOption("race", !randoPage.rv.race) }
                                Btn {
                                    Layout.fillWidth: true
                                    primary: true
                                    enabled: randoPage.rv.ready && !!randoPage.rv.game
                                    text: app.tr("Créer la seed et l'installer", app.lang)
                                    onClicked: { app.randoMake(true); logOpen = true }
                                }
                                Btn {
                                    Layout.fillWidth: true
                                    enabled: randoPage.rv.ready && !!randoPage.rv.game
                                    text: app.tr("Créer sans l'envoyer", app.lang)
                                    onClicked: { app.randoMake(false); logOpen = true }
                                }
                                Text { text: app.tr("Code des réglages (pour les partager)", app.lang); color: c.dim; font.pixelSize: 12 }
                                TextField {
                                    id: codeField
                                    Layout.fillWidth: true
                                    color: c.text; font.pixelSize: 12
                                    placeholderText: app.tr("colle un code ici pour l'importer", app.lang); placeholderTextColor: c.dim
                                    background: Rectangle { radius: 10; color: c.bg; border.color: codeField.activeFocus ? c.accent : c.line }
                                }
                                RowLayout {
                                    spacing: 8
                                    Btn { text: app.tr("Obtenir le code", app.lang); enabled: randoPage.rv.ready; onClicked: { codeField.text = app.randoString(); codeField.selectAll(); codeField.copy() } }
                                    Btn { text: app.tr("Importer", app.lang); enabled: randoPage.rv.ready && codeField.text !== ""; onClicked: app.randoImport(codeField.text) }
                                }
                                Rectangle { Layout.fillWidth: true; height: 1; color: c.line }
                                Text { text: app.tr("Mes seeds (", app.lang) + (randoPage.rv.history || []).length + ")"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim { visible: (randoPage.rv.history || []).length === 0; Layout.fillWidth: true; font.pixelSize: 12; text: app.tr("Aucune pour l'instant. Chaque seed créée reste ici : la console n'en a qu'une, les autres attendent sur ce PC.", app.lang) }
                                Repeater {
                                    model: randoPage.rv.history || []
                                    delegate: Card {
                                        id: sd
                                        required property var modelData
                                        Layout.fillWidth: true
                                        implicitHeight: sdCol.implicitHeight + 24
                                        color: modelData.current ? c.card2 : c.card
                                        border.color: modelData.current ? c.accent : c.line
                                        ColumnLayout {
                                            id: sdCol
                                            x: 14; y: 12; width: parent.width - 28
                                            spacing: 6
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text { text: sd.modelData.seed; color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                                                Text { visible: sd.modelData.current; text: app.tr("Sur la console", app.lang); color: c.accent; font.pixelSize: 12 }
                                            }
                                            Dim {
                                                Layout.fillWidth: true; font.pixelSize: 11
                                                text: sd.modelData.date + (sd.modelData.race ? app.tr(" · course", app.lang) : "") + (sd.modelData.look ? " · " + sd.modelData.look : "") + (sd.modelData.built ? "" : app.tr(" · mod refait à l'installation", app.lang)) + (sd.modelData.saves ? app.tr(" · 💾 sauvegarde gardée", app.lang) : "")
                                            }
                                            RowLayout {
                                                spacing: 6
                                                Btn { visible: !sd.modelData.current; text: app.tr("Installer", app.lang); implicitHeight: 32; onClicked: { app.randoInstall(sd.modelData.id); logOpen = true } }
                                                Btn {
                                                    text: app.tr("Couleurs", app.lang); implicitHeight: 32; onClicked: { app.randoRecolor(sd.modelData.id); logOpen = true }
                                                    ToolTip.text: app.tr("Refait le mod de cette seed avec l'apparence choisie à gauche, et le met sur la console (la seed ne change pas)", app.lang)
                                                    ToolTip.visible: hovered; ToolTip.delay: 400
                                                }
                                                Btn { text: sd.modelData.spoiler_file ? app.tr("Solution", app.lang) : app.tr("Dossier", app.lang); implicitHeight: 32; onClicked: app.randoOpen(sd.modelData.id) }
                                                Btn { visible: !sd.modelData.current; text: "✕"; implicitHeight: 32; onClicked: app.randoForget(sd.modelData.id) }
                                            }
                                        }
                                    }
                                }
                                Btn { visible: !!randoPage.rv.current; text: app.tr("Retirer le randomizer de la console", app.lang); onClicked: { app.randoUninstall(); logOpen = true } }
                                Btn {
                                    text: app.tr("Journaux de NX2 BreRun", app.lang); onClicked: { app.randoBrerunLogs(); logOpen = true }
                                    ToolTip.text: app.tr("Copie depuis la console ce que NX2 BreRun a noté au dernier lancement du jeu (mods appliqués, erreurs, plantage)", app.lang)
                                    ToolTip.visible: hovered; ToolTip.delay: 400
                                }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 12
                                    text: app.tr("Sur la Switch 2 : dans NX2 BreRun, Y sur Ocarina of Time → Mods : le pack « OOTRR » doit être sur On. Au lancement, la ligne « Randomizer » sous le logo montre que le mod est chargé. Chaque seed a ses sauvegardes : en partant de la console elles restent sur ce PC avec elle, et reviennent quand tu la réinstalles ; une nouvelle seed trouve un emplacement vide. Il faut la version 1.1.1 du jeu.", app.lang)
                                }
                            }
                        }
                    }
                }

                // ---------------------------------------------------------------- the console
                Flickable {
                    contentHeight: conCol.implicitHeight + 64
                    clip: true
                    ColumnLayout {
                        id: conCol
                        x: 40; y: 36
                        width: parent.width - 80
                        spacing: 18
                        Heading { text: app.tr("Console", app.lang) }
                        Dim { Layout.fillWidth: true; text: app.tr("Sur la Switch, ouvre Retro Switch (en maintenant R au lancement d'un jeu, pour avoir toute la mémoire). Tant qu'il est à l'écran, la carte SD est joignable par câble USB et par Wi-Fi.", app.lang) }
                        Row {
                            spacing: 10
                            Repeater {
                                model: [{ k: "usb", t: app.tr("USB", app.lang) }, { k: "ftp", t: app.tr("Wi-Fi (FTP)", app.lang) }, { k: "sd", t: app.tr("Carte SD sur ce PC", app.lang) }, { k: "folder", t: app.tr("Dossier", app.lang) }]
                                delegate: Pill { required property var modelData; label: modelData.t; on: app.settings.a_link === modelData.k; onClicked: app.set("a_link", modelData.k) }
                            }
                        }
                        Card {
                            Layout.fillWidth: true
                            implicitHeight: lcol.implicitHeight + 40
                            ColumnLayout {
                                id: lcol
                                x: 20; y: 20; width: parent.width - 40
                                spacing: 14
                                Dim {
                                    visible: app.settings.a_link === "usb"
                                    Layout.fillWidth: true
                                    text: app.tr("Branche la Switch au PC avec un câble USB-C : elle apparaît comme un téléphone (MTP), sans pilote à installer. Windows uniquement.", app.lang)
                                }
                                RowLayout {
                                    visible: app.settings.a_link === "ftp"
                                    spacing: 12
                                    Field { label: app.tr("Adresse de la console (affichée en bas du menu)", app.lang); key: "ftp_host"; folder: false }
                                    Field { label: app.tr("Port", app.lang); key: "ftp_port"; folder: false; Layout.preferredWidth: 120; Layout.fillWidth: false }
                                }
                                Field { visible: app.settings.a_link === "sd"; label: app.tr("La carte SD de la Switch (son lecteur)", app.lang); key: "m_sd" }
                                Field { visible: app.settings.a_link === "folder"; label: app.tr("Un dossier rangé comme la carte, à copier plus tard", app.lang); key: "m_dest" }
                                RowLayout {
                                    spacing: 10
                                    Btn { text: app.tr("Tester la connexion", app.lang); onClicked: app.testLink() }
                                    Text { text: app.linkInfo; color: c.ok; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                            }
                        }
                        Card {
                            Layout.fillWidth: true
                            implicitHeight: 110
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 20
                                spacing: 16
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 4
                                    Text { text: app.tr("Le menu Retro Switch", app.lang); color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Dim { Layout.fillWidth: true; text: app.tr("Tous tes jeux, console par console, sur la Switch : /switch/retro-switch.nro. La première fois, copie-le sur la carte SD (ou par le FTP du menu Homebrew).", app.lang); font.pixelSize: 13 }
                                }
                                Btn { text: app.tr("Installer le menu", app.lang); primary: true; onClicked: app.installLauncher() }
                            }
                        }
                        // the menu's themes: Recalbox's, translated (their consoles' pictures, logos and backgrounds); chosen on the Switch
                        Card {
                            Layout.fillWidth: true
                            implicitHeight: themesCol.implicitHeight + 40
                            ColumnLayout {
                                id: themesCol
                                x: 20; y: 20; width: parent.width - 40
                                spacing: 10
                                Text { text: app.tr("Thèmes du menu", app.lang); color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 13
                                    text: app.tr("Le menu garde son look, « Retro Switch ». Un thème de Recalbox (son dossier, ou son .zip) peut s'y ajouter : l'app en traduit les images et les logos des consoles et leurs fonds. Sur la Switch : Réglages (−) → Toutes les consoles → « Thème du menu ».", app.lang)
                                }
                                Repeater {
                                    model: app.menuThemes
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        spacing: 12
                                        Text { text: modelData.name; color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                                        Dim {
                                            Layout.fillWidth: true; font.pixelSize: 12
                                            text: modelData.logos + app.tr(" logos · ", app.lang) + modelData.consoles + app.tr(" images de console · ", app.lang) + modelData.backgrounds + app.tr(" fonds", app.lang)
                                        }
                                        Btn { text: app.tr("Retirer", app.lang); implicitHeight: 30; onClicked: app.removeTheme(modelData.id) }
                                    }
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Btn { text: app.tr("Importer un thème (dossier)…", app.lang); onClicked: themeDirDlg.open() }
                                    Btn { text: app.tr("Importer un thème (.zip)…", app.lang); onClicked: themeZipDlg.open() }
                                    Btn { text: app.tr("Envoyer les thèmes", app.lang); enabled: app.menuThemes.length > 0; onClicked: { app.sendThemes(); logOpen = true } }
                                }
                            }
                        }
                        // the menu's collections (made on the console, B → Collections): read from its card, a picture for each, shown
                        // in the menu's column
                        Card {
                            Layout.fillWidth: true
                            implicitHeight: colsCol.implicitHeight + 40
                            ColumnLayout {
                                id: colsCol
                                x: 20; y: 20; width: parent.width - 40
                                spacing: 10
                                Text { text: app.tr("Collections du menu", app.lang); color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 13; wrapMode: Text.WordWrap
                                    text: app.tr("Les collections se font sur la Switch (B → Collections). « Lire les collections » les prend sur la console ; une image pour chacune s'affiche dans la colonne du menu, à côté de son nom, et un fond d'écran derrière ses jeux. Clic droit sur un bouton : retirer.", app.lang)
                                }
                                Repeater {
                                    model: app.collections
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        spacing: 12
                                        Rectangle {
                                            Layout.preferredWidth: 60; Layout.preferredHeight: 44; radius: 8
                                            color: Qt.rgba(232 / 255, 170 / 255, 20 / 255, 0.15)
                                            Image { anchors.fill: parent; anchors.margins: 4; source: modelData.picture; cache: false; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true }
                                        }
                                        Text { text: modelData.name; color: c.text; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Dim { text: modelData.rules + app.tr(" règle(s)", app.lang); font.pixelSize: 12 }
                                        Btn {
                                            text: app.tr("Image…", app.lang); implicitHeight: 30
                                            onClicked: { colPicDlg.target = modelData.id; colPicDlg.open() }
                                            MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: app.setCollectionPicture(modelData.id, "") }
                                        }
                                        Image {
                                            source: modelData.background; visible: source != ""; cache: false
                                            Layout.preferredHeight: 30; Layout.preferredWidth: 53; fillMode: Image.PreserveAspectCrop; smooth: true
                                        }
                                        Btn {
                                            text: app.tr("Fond d'écran…", app.lang); implicitHeight: 30
                                            onClicked: { bgDlg.target = modelData.id; bgDlg.open() }
                                            MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: app.setBackground(modelData.id, "") }
                                        }
                                    }
                                }
                                Dim { visible: app.collections.length === 0; text: app.tr("Pas encore lues (ou aucune sur la console).", app.lang); font.pixelSize: 13 }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Btn { text: app.tr("Lire les collections", app.lang); primary: true; onClicked: { app.readCollections(); logOpen = true } }
                                    Btn { text: app.tr("Envoyer les images", app.lang); enabled: app.collections.length > 0; onClicked: { app.sendCollectionPictures(); logOpen = true } }
                                }
                            }
                        }
                        // the menu's background music: for every console, or for one (its tab plays its own, else all's)
                        Card {
                            Layout.fillWidth: true
                            implicitHeight: musicCol.implicitHeight + 40
                            ColumnLayout {
                                id: musicCol
                                x: 20; y: 20; width: parent.width - 40
                                spacing: 10
                                property string target: "all"
                                property var list: app.musicTracks(target)
                                Connections { target: app; function onMusicChanged() { musicCol.list = app.musicTracks(musicCol.target) } }
                                onTargetChanged: list = app.musicTracks(target)
                                Text { text: app.tr("Musique du menu", app.lang); color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 13
                                    text: app.tr("Des MP3, OGG ou WAV, joués l'un après l'autre derrière le menu : ceux d'une console sur son onglet, sinon ceux pour toutes. Sur la Switch : Réglages (−) → Toutes les consoles → « Musique du menu » (allumée ou coupée) et son volume.", app.lang)
                                }
                                RowLayout {
                                    spacing: 10
                                    Dim { text: app.tr("Pour :", app.lang); font.pixelSize: 13 }
                                    ComboBox {
                                        id: musicTarget
                                        Layout.preferredWidth: 260
                                        model: app.musicTargets
                                        textRole: "name"
                                        onActivated: musicCol.target = app.musicTargets[currentIndex].id
                                    }
                                    Dim { text: musicCol.list.length ? musicCol.list.length + app.tr(" musique(s)", app.lang) : app.tr("aucune", app.lang); font.pixelSize: 13 }
                                }
                                Repeater {
                                    model: musicCol.list
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        spacing: 12
                                        Text { text: "♪ " + modelData.name; color: c.text; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Dim { text: modelData.sizeText; font.pixelSize: 12 }
                                        Btn { text: app.tr("Retirer", app.lang); implicitHeight: 30; onClicked: app.removeMusic(musicCol.target, modelData.name) }
                                    }
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Btn { text: app.tr("Ajouter des musiques…", app.lang); primary: true; onClicked: musicDlg.open() }
                                    Btn { text: app.tr("Envoyer les musiques", app.lang); onClicked: { app.sendMusic(); logOpen = true } }
                                }
                            }
                        }
                    }
                }

                // ---------------------------------------------------------------- what's needed
                Flickable {
                    contentHeight: reqCol.implicitHeight + 64
                    clip: true
                    ColumnLayout {
                        id: reqCol
                        x: 40; y: 36
                        width: parent.width - 80
                        spacing: 12
                        RowLayout {
                            Layout.fillWidth: true
                            Heading { text: app.tr("Prérequis", app.lang); Layout.fillWidth: true }
                            Btn { text: app.tr("Vérifier à nouveau", app.lang); onClicked: app.checkRequirements() }
                        }
                        Dim { Layout.fillWidth: true; text: app.tr("Ce qu'il faut pour compiler les jeux 3DS. Les consoles rétro n'ont besoin de rien de tout ça.", app.lang) }
                        Repeater {
                            model: app.requirements
                            delegate: Card {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: rq.implicitHeight + 28
                                RowLayout {
                                    id: rq
                                    x: 18; y: 14; width: parent.width - 36
                                    spacing: 14
                                    Rectangle {
                                        width: 28; height: 28; radius: 14
                                        color: modelData.ok ? Qt.rgba(0.24, 0.86, 0.52, 0.2) : modelData.optional ? c.card2 : Qt.rgba(1, 0.77, 0, 0.2)
                                        Text { anchors.centerIn: parent; text: modelData.ok ? "✓" : modelData.optional ? "–" : "!"; color: modelData.ok ? c.ok : modelData.optional ? c.dim : c.warn; font.bold: true }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Text { text: modelData.name + (modelData.optional ? app.tr("  (facultatif)", app.lang) : ""); color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                                        Dim { text: modelData.used + " · " + modelData.detail; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideMiddle; wrapMode: Text.NoWrap }
                                    }
                                    Repeater {
                                        model: modelData.ok ? [] : modelData.fixes
                                        delegate: Btn {
                                            required property var modelData
                                            text: modelData.label
                                            implicitHeight: 34
                                            onClicked: {
                                                var a = modelData.action
                                                if (a[0] === "pick_file") { pickDlg.key = a[1]; pickDlg.open() }
                                                else if (a[0] === "pick_dir") { pickDirDlg.key = a[1]; pickDirDlg.open() }
                                                else if (a[0] === "sysarc") { pickDirDlg.key = "sysarc"; pickDirDlg.open() }
                                                else app.requirementAction(a)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // ---------------------------------------------------------------- settings
                Flickable {
                    contentHeight: setCol.implicitHeight + 64
                    clip: true
                    ColumnLayout {
                        id: setCol
                        x: 40; y: 36
                        width: Math.min(parent.width - 80, 900)
                        spacing: 18
                        Heading { text: app.tr("Réglages", app.lang) }
                        // the window's language (and its messages): French or English
                        RowLayout {
                            spacing: 12
                            Text { text: "Langue / Language"; color: c.text; font.pixelSize: 14 }
                            Pill { label: "Français"; tone: c.accent; on: app.lang === "fr"; onClicked: app.setLang("fr") }
                            Pill { label: "English"; tone: c.accent; on: app.lang === "en"; onClicked: app.setLang("en") }
                        }
                        // Retro Switch's own updates (self_update.py)
                        RowLayout {
                            spacing: 12
                            Toggle { label: app.tr("Chercher les mises à jour de Retro Switch au démarrage", app.lang); on: app.settings.a_self_update !== false; onClicked: app.set("a_self_update", !on) }
                            Btn { text: app.tr("Chercher maintenant", app.lang); onClicked: app.checkSelfUpdate() }
                            Dim { font.pixelSize: 12; text: app.selfUpdate.current_date ? app.tr("Cette version : ", app.lang) + app.selfUpdate.current_date.substring(0, 10) : "" }
                        }
                        Field { label: app.tr("Les jeux 3DS extraits (un dossier par jeu)", app.lang); key: "m_games" }
                        Field { label: app.tr("Dossier de compilation (court : Windows limite les chemins à 260 caractères)", app.lang); key: "work" }
                        Field { label: app.tr("Ta bibliothèque de ROM rétro", app.lang); key: "a_library" }
                        Field { label: app.tr("Tes clés 3DS (boot9.bin, seeddb.bin), pour les dumps chiffrés", app.lang); key: "m_3ds_keys" }
                        Field { label: app.tr("devkitPro", app.lang); key: "devkitpro" }
                        Field { label: app.tr("Compilations en parallèle", app.lang); key: "m_jobs"; folder: false }
                        Field {
                            label: app.tr("Jeton GitHub (facultatif) : sans compte, GitHub limite ce PC à 60 demandes par heure ; avec un jeton, 5000", app.lang)
                            key: "a_github_token"; folder: false; secret: true
                            hint: app.tr("github.com → Settings → Developer settings → Fine-grained tokens : un jeton sans aucune permission suffit", app.lang)
                        }
                        Dim { Layout.fillWidth: true; font.pixelSize: 12; text: app.tr("Retro Switch réunit 3ds-nx (Olmectron) et 3Dii U Switch, sur le recompilateur 3dsrecomp, sous licence EUPL-1.2. Les émulateurs sont ceux de RetroArch (libretro), téléchargés chez eux. Utilise uniquement tes propres dumps et ROM.", app.lang) }
                    }
                }
            }

            // ---------------------------------------------------------------- the job and its log
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: logOpen ? 300 : 64
                color: c.side
                border.color: c.line
                Behavior on Layout.preferredHeight { NumberAnimation { duration: 150 } }
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    anchors.leftMargin: 24
                    anchors.rightMargin: 24
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 14
                        Text { text: app.busy ? app.tr("En cours", app.lang) : app.tr("Prêt", app.lang); color: app.busy ? c.accent : c.dim; font.pixelSize: 13; font.weight: Font.DemiBold }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Text { text: app.progressLabel || app.tr("Aucune tâche", app.lang); color: c.text; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }
                            ProgressBar {
                                Layout.fillWidth: true
                                visible: app.busy
                                from: 0; to: 1
                                value: app.progress < 0 ? 0 : app.progress
                                indeterminate: app.progress < 0
                                background: Rectangle { implicitHeight: 4; radius: 2; color: c.card2 }
                            }
                        }
                        Btn {
                            visible: app.queue.length > 0
                            text: app.tr("File (", app.lang) + app.queue.length + ")"
                            implicitHeight: 34
                            onClicked: queuePop.open()
                        }
                        Btn { visible: app.busy; text: app.tr("Arrêter", app.lang); implicitHeight: 34; onClicked: app.stop() }
                        Btn { text: logOpen ? app.tr("Masquer le journal", app.lang) : app.tr("Journal", app.lang); implicitHeight: 34; onClicked: logOpen = !logOpen }
                    }
                    ScrollView {
                        visible: logOpen
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        TextArea {
                            id: logArea
                            readOnly: true
                            text: app.log
                            color: c.dim
                            font.family: "monospace"
                            font.pixelSize: 12
                            wrapMode: TextArea.WrapAnywhere
                            background: Rectangle { color: c.bg; radius: 8 }
                            onTextChanged: cursorPosition = length
                        }
                    }
                }
            }
        }
    }

    // ---------------------------------------------------------------- short messages
    Rectangle {
        id: toastBox
        property string msg
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height - (logOpen ? 300 : 64) - height - 16
        width: Math.min(toastText.implicitWidth + 40, parent.width - 80)
        height: 44
        radius: 22
        color: c.card2
        border.color: c.line
        opacity: 0
        Text { id: toastText; anchors.centerIn: parent; text: toastBox.msg; color: c.text; font.pixelSize: 14; elide: Text.ElideRight; width: parent.width - 30; horizontalAlignment: Text.AlignHCenter }
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Timer { id: toastTimer; interval: 3500; onTriggered: toastBox.opacity = 0 }
        Connections {
            target: app
            function onToast(m) { toastBox.msg = m; toastBox.opacity = 1; toastTimer.restart() }
        }
    }
}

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
    title: "Retro Switch"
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
        readonly property color red: "#E60012"
        readonly property color ok: "#3DDC84"
        readonly property color warn: "#FFC400"
    }

    property string page: startPage
    property string retroSys: startSys || "gb"
    property var curSys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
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
        implicitHeight: 40
        leftPadding: 18
        rightPadding: 18
        font.pixelSize: 14
        contentItem: Text {
            text: b.text
            font: b.font
            color: b.enabled ? (b.primary ? "#0B0D10" : c.text) : c.dim
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 20
            color: !b.enabled ? c.card : b.primary ? (b.down ? Qt.darker(c.accent, 1.2) : b.hovered ? Qt.lighter(c.accent, 1.1) : c.accent)
                                       : (b.down ? Qt.darker(b.tone, 1.2) : b.hovered ? Qt.lighter(b.tone, 1.25) : b.tone)
            border.color: b.primary ? "transparent" : c.line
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
                background: Rectangle { radius: 10; color: c.bg; border.color: tf.activeFocus ? c.accent : c.line }
                onEditingFinished: app.set(f.key, text)
            }
            Btn {
                visible: f.folder
                text: "Choisir…"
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
        title: "Des jeux 3DS (dumps)"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Jeux 3DS (*.3ds *.cci *.cia *.cxi *.app)", "Tous les fichiers (*)"]
        onAccepted: { var k = app.addDumps(selectedFiles); if (k) selectedGame = k; page = "games" }
    }
    FileDialog {
        id: modFileDlg
        title: "Des mods (fichiers)"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Mods (*.zip *.7z *.ips *.bps *.bin)", "Tous les fichiers (*)"]
        onAccepted: app.addMods(selectedGame, selectedFiles)
    }
    FolderDialog {
        id: modDirDlg
        title: "Un mod (dossier : romfs/, code.ips, textures...)"
        onAccepted: app.addMods(selectedGame, [selectedFolder])
    }
    FileDialog {
        id: romDlg
        title: "Des ROM"
        fileMode: FileDialog.OpenFiles
        onAccepted: app.addRoms(retroSys, selectedFiles)
    }
    FolderDialog { id: themeDirDlg; title: "Le dossier d'un thème Recalbox (celui avec theme.xml)"; onAccepted: app.importTheme(selectedFolder) }
    FileDialog {
        id: themeZipDlg
        title: "Un thème Recalbox en .zip"
        nameFilters: ["Archive zip (*.zip)"]
        onAccepted: app.importTheme(selectedFile)
    }
    FileDialog {
        id: consolePicDlg
        property string target: retroSys  // (the Switch's dumps: the Switch's tab or the Switch 2's)
        title: "Une image pour la console (dans le menu de la Switch)"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp)"]
        onAccepted: app.setConsolePicture(target, selectedFile)
    }
    FileDialog {
        id: bgDlg
        property string target
        title: "Un fond d'écran pour cet onglet du menu (1280×720, recadré)"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp)"]
        onAccepted: app.setBackground(target, selectedFile)
    }
    FileDialog {
        id: colPicDlg
        property string target
        title: "Une image pour la collection (dans le menu de la Switch)"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp)"]
        onAccepted: app.setCollectionPicture(target, selectedFile)
    }
    FileDialog {
        id: musicDlg
        title: "Des musiques pour le menu (MP3, OGG, WAV)"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Musiques (*.mp3 *.ogg *.wav)", "Tous les fichiers (*)"]
        onAccepted: app.addMusic(musicCol.target, selectedFiles)
    }
    FolderDialog { id: mugenDirDlg; title: "Un pack M.U.G.E.N (son dossier : chars/, stages/…, ou un personnage)"; onAccepted: app.addMugenPack(selectedFolder) }
    FileDialog {
        id: mugenZipDlg
        title: "Un pack M.U.G.E.N en .zip"
        nameFilters: ["Pack (*.zip)"]
        onAccepted: app.addMugenPack(selectedFile)
    }
    FileDialog {
        id: nroDlg
        title: "Le .nro de l'émulateur"
        nameFilters: ["Programme Switch (*.nro)"]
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
        title: "La base de GameTDB (switchtdb.zip, téléchargé sur www.gametdb.com)"
        nameFilters: ["Base GameTDB (*.zip *.xml)", "Tous les fichiers (*)"]
        onAccepted: app.importGameTdb(selectedFile)
    }
    FileDialog {
        id: coverFileDlg
        title: "Une image pour la jaquette"
        nameFilters: ["Images (*.png *.jpg *.jpeg)"]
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
            Text { text: "Supprimer « " + (removePop.rom.title || "") + " » ?"; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 13
                text: (removePop.rom.onCard === "only" ? "Il est retiré de la carte de la console (il n'est pas sur ce PC)."
                                                       : "Il est retiré de la bibliothèque de ce PC, et de la carte de la console (tout de suite si elle est branchée, sinon la prochaine fois).")
                      + " Ses jaquettes et images partent avec lui ; ses sauvegardes restent. On ne peut pas le récupérer ensuite."
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                Btn { text: "Annuler"; onClicked: removePop.close() }
                Btn { primary: true; text: "Supprimer"; onClicked: { app.removeRom(retroSys, removePop.rom.file); removePop.close() } }
            }
        }
    }
    // a Switch game's mods (switch_mods.py): kept on the PC as on the card, sent to NX2 BreRun's folder for the game, turned on there
    FileDialog {
        id: swModFileDlg
        title: "Un mod pour ce jeu (.zip, .7z, .rar, ou un patch .ips / .pchtxt)"
        nameFilters: ["Mods (*.zip *.7z *.rar *.ips *.ips32 *.pchtxt)", "Tous les fichiers (*)"]
        onAccepted: app.addSwitchMod(swModPop.file, selectedFile)
    }
    FolderDialog { id: swModDirDlg; title: "Le dossier du mod (déjà décompressé)"; onAccepted: app.addSwitchMod(swModPop.file, selectedFolder) }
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
            Text { text: "Mods de « " + swModPop.title + " »"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 12
                text: swModPop.info.tid
                      ? "Title id " + swModPop.info.tid + " · " + swModPop.info.brerun + " · sur la console : " + swModPop.info.folder + "/"
                      : "Le nom du dump ne dit pas son title id : mets celui que BreRun affiche pour ce jeu (Y sur le jeu), 16 caractères comme 0100152000022000."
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
                Btn { text: "Garder ce title id"; onClicked: swModPop.tidError = app.setSwitchTid(swModPop.file, tidField.text) }
                Dim { visible: !!swModPop.tidError; color: c.warn; font.pixelSize: 12; Layout.fillWidth: true; text: swModPop.tidError }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                enabled: !!swModPop.info.tid
                Btn { primary: true; text: "Ajouter un mod (.zip, .7z, .rar, .ips)…"; onClicked: swModFileDlg.open() }
                Btn { text: "Ajouter un dossier…"; onClicked: swModDirDlg.open() }
                Btn { text: "Renvoyer sur la console"; enabled: (swModPop.info.mods || []).length > 0; onClicked: app.sendSwitchMods(swModPop.file) }
                Btn { text: "Dossier sur ce PC"; onClicked: app.openSwitchMods(swModPop.file) }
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
                                text: modelData.kind === "romfs" ? "Pack RomFS · " + modelData.files + " fichiers · " + modelData.size
                                                                 : "Patchs de code (.ips) · " + modelData.files + " fichier(s) · à allumer dans BreRun en mode Direct"
                            }
                        }
                        Pill {
                            visible: modelData.kind === "romfs"
                            label: modelData.on ? "Allumé" : "Éteint"; on: modelData.on
                            onClicked: app.setSwitchModOn(swModPop.file, modelData.name, !modelData.on)
                        }
                        Btn { text: "↑"; implicitHeight: 34; leftPadding: 12; rightPadding: 12; enabled: index > 0; onClicked: app.moveSwitchMod(swModPop.file, modelData.name, -1) }
                        Btn { text: "↓"; implicitHeight: 34; leftPadding: 12; rightPadding: 12; enabled: index < (swModPop.info.mods || []).length - 1; onClicked: app.moveSwitchMod(swModPop.file, modelData.name, 1) }
                        Btn { text: "Retirer"; implicitHeight: 34; onClicked: app.removeSwitchMod(swModPop.file, modelData.name) }
                    }
                }
                Dim { anchors.centerIn: parent; width: parent.width - 40; horizontalAlignment: Text.AlignHCenter; visible: (swModPop.info.mods || []).length === 0
                      text: "Pas encore de mod pour ce jeu. Un mod de GameBanana ou d'ailleurs (son .zip, tel quel) : l'app trouve son romfs/, le range comme BreRun le veut et l'allume." }
            }
            Dim {
                Layout.fillWidth: true; font.pixelSize: 12
                text: "Chaque changement part tout de suite sur la console (USB ou FTP). Les packs allumés le sont aussi dans BreRun (Y sur le jeu → Mods) ; le dernier de la liste gagne quand deux changent le même fichier. Prends un mod fait pour ta version du jeu."
            }
            RowLayout { Item { Layout.fillWidth: true } Btn { text: "Fermer"; onClicked: swModPop.close() } }
        }
    }
    // the list of tasks: the one running, then those waiting their turn (each starts by itself when the one before ends)
    // a Switch 1 save onto the Switch 2: into a BreRun slot of a dump's game, or beside JKSV-NS2's backups of an installed game
    FolderDialog { id: saveDirDlg; title: "La sauvegarde Switch 1 (son dossier, fait par JKSV)"; onAccepted: savePop.src = selectedFolder }
    FileDialog { id: saveZipDlg; title: "La sauvegarde Switch 1 (.zip de JKSV)"; nameFilters: ["Sauvegarde JKSV (*.zip)", "Tous les fichiers (*)"]; onAccepted: savePop.src = selectedFile }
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
            Text { text: "Sauvegarde Switch 1 → Switch 2"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Dim {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12
                text: "Sur la Switch 1, JKSV range ses sauvegardes dans /JKSV/<le jeu>/<la sauvegarde>/ (un dossier, ou un .zip). Copie-la sur le PC (carte de la Switch 1 dans le PC, ou FTP de JKSV), puis choisis-la ici. Le même jeu, dans sa version Switch 1."
            }
            RowLayout {
                spacing: 8
                Text { text: "1."; color: c.accent; font.pixelSize: 15; font.weight: Font.DemiBold }
                Btn { text: "Son dossier…"; onClicked: saveDirDlg.open() }
                Btn { text: "Son .zip…"; onClicked: saveZipDlg.open() }
                Dim { Layout.fillWidth: true; font.pixelSize: 12; elide: Text.ElideMiddle; text: savePop.src ? decodeURIComponent(String(savePop.src).replace("file:///", "").replace("file://", "")) : "Pas encore choisie" }
            }
            RowLayout {
                spacing: 8
                Text { text: "2."; color: c.accent; font.pixelSize: 15; font.weight: Font.DemiBold }
                Pill { label: "Jeu lancé par NX2 BreRun (dump)"; on: savePop.mode === "brerun"; onClicked: { savePop.mode = "brerun"; savePop.target = "" } }
                Pill { label: "Jeu installé (JKSV-NS2)"; on: savePop.mode === "jksv"; onClicked: { savePop.mode = "jksv"; savePop.target = "" } }
            }
            Dim {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12
                text: savePop.mode === "brerun"
                      ? "La sauvegarde va dans un emplacement libre de BreRun pour ce jeu (contents/[title id]/saves/direct/slot-N/) : rien n'est écrasé. Il suffira de choisir cet emplacement dans BreRun."
                      : "JKSV-NS2 doit déjà avoir un dossier pour ce jeu : ouvre-le une fois sur la Switch 2 et fais une sauvegarde du jeu. La sauvegarde Switch 1 va à côté, tu la restaures dans JKSV-NS2."
            }
            Btn { visible: savePop.mode === "jksv"; text: app.jksv.read ? "Relire les jeux de JKSV-NS2 sur la console" : "Lire les jeux de JKSV-NS2 sur la console"; onClicked: app.readJksv() }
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
                            label: savePop.mode === "brerun" ? (modelData.title + (modelData.tid ? "" : "  (sans title id)")) : (modelData.folder + "  (" + modelData.backups.length + ")")
                            on: savePop.target === key
                            opacity: savePop.mode === "brerun" && !modelData.tid ? 0.4 : 1
                            onClicked: if (savePop.mode !== "brerun" || modelData.tid) savePop.target = key
                        }
                    }
                }
                Dim {
                    anchors.centerIn: parent
                    visible: targetFlow.children.length <= 1
                    text: savePop.mode === "brerun" ? "Aucun dump Switch dans la bibliothèque." : app.jksv.read ? "Aucun dossier de jeu de JKSV-NS2 sur la console." : ""
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: "Installer JKSV-NS2"; visible: savePop.mode === "jksv"; onClicked: app.installJksv() }
                Item { Layout.fillWidth: true }
                Btn { text: "Fermer"; onClicked: savePop.close() }
                Btn {
                    primary: true
                    enabled: !!savePop.src && savePop.target !== ""
                    text: "Envoyer la sauvegarde"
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
            Text { text: "File des tâches"; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Dim { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "Chaque tâche démarre toute seule quand celle d'avant est finie, même si elle a échoué. Tu peux en ajouter à tout moment : compilations, ROM, envois…" }
            Rectangle {
                Layout.fillWidth: true; height: 40; radius: 8; color: c.card2; visible: app.busy
                Text { anchors.verticalCenter: parent.verticalCenter; x: 12; width: parent.width - 24; text: "En cours : " + app.progressLabel; color: c.accent; font.pixelSize: 13; elide: Text.ElideRight }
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
                Dim { anchors.centerIn: parent; visible: app.queue.length === 0; text: "Rien en attente." }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: "Vider la file"; visible: app.queue.length > 0; onClicked: app.clearQueue() }
                Item { Layout.fillWidth: true }
                Btn { text: "Fermer"; onClicked: queuePop.close() }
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
            Text { text: "Jaquette de « " + (coverPop.rom.title || "") + " »"; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                TextField {
                    id: query
                    Layout.fillWidth: true
                    color: c.text; font.pixelSize: 14
                    placeholderText: "Nom du jeu (en anglais souvent : libretro suit No-Intro)"
                    background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                    onAccepted: coverPop.search()
                }
                Btn { text: "Chercher"; onClicked: coverPop.search() }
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
                Dim { anchors.centerIn: parent; visible: coverPop.found.length === 0; text: "Aucune jaquette trouvée : essaie un autre nom, ou une image à toi." }
            }
            RowLayout {  // (a Switch game: its code on GameTDB, when its name isn't enough to find it there)
                visible: retroSys === "switch"
                Layout.fillWidth: true
                spacing: 8
                Dim { text: "Code GameTDB :"; font.pixelSize: 13 }
                TextField {
                    id: tdbCode
                    Layout.preferredWidth: 120
                    color: c.text; font.pixelSize: 14; font.family: "monospace"
                    placeholderText: "AAACA"
                    background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                }
                Btn { text: "Garder"; onClicked: { var e = app.setGameTdbCode(coverPop.rom.file, tdbCode.text); tdbErr.text = e; if (!e) coverPop.close() } }
                Dim { id: tdbErr; color: c.warn; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                      text: ""; visible: text !== "" }
                Dim { visible: tdbErr.text === ""; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                      text: "celui de l'adresse de sa page (gametdb.com/Switch/AAACA)" }
            }
            RowLayout {
                Layout.fillWidth: true
                Btn { text: "Image sur ce PC…"; onClicked: coverFileDlg.open() }
                Btn { text: "Image en URL…"; onClicked: { coverUrl.text = ""; coverUrlPop.open(); coverUrl.forceActiveFocus() } }
                Item { Layout.fillWidth: true }
                Btn { text: "Fermer"; onClicked: coverPop.close() }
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
            Text { text: "Jaquette depuis un lien"; color: c.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Dim { text: "Sur le site, clic droit sur l'image → « Copier l'adresse de l'image », puis colle-la ici (Ctrl+V). L'image est téléchargée, réduite, renommée comme la ROM et rangée avec les jaquettes.\nSi le site refuse le téléchargement : clic droit sur l'image → « Copier l'image », puis « Coller l'image copiée »."; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            TextField {
                id: coverUrl
                Layout.fillWidth: true
                color: c.text; font.pixelSize: 14
                placeholderText: "https://…/jaquette.jpg"
                selectByMouse: true
                background: Rectangle { color: c.bg; radius: 8; border.color: c.line }
                onAccepted: coverUrlPop.go()
            }
            RowLayout {
                Layout.fillWidth: true
                Btn {
                    text: "Coller l'image copiée"
                    onClicked: {
                        var said = app.coverFromClipboard(retroSys, coverPop.rom.file)
                        if (said === "ok") { coverUrlPop.close(); coverPop.close() }
                        else if (said.indexOf("url:") === 0) coverUrl.text = said.substring(4)
                    }
                }
                Item { Layout.fillWidth: true }
                Btn { text: "Annuler"; onClicked: coverUrlPop.close() }
                Btn { text: "Télécharger"; enabled: coverUrl.text.trim().length > 0; onClicked: coverUrlPop.go() }
            }
        }
    }
    FileDialog {
        id: biosDlg
        title: "Le BIOS de la console (scph5502.bin pour une PlayStation européenne…)"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["BIOS (*.bin *.BIN)", "Tous les fichiers (*)"]
        onAccepted: app.installBios(retroSys, selectedFiles)
    }
    FileDialog {
        id: firmDlg
        title: "Les fichiers du firmware de la PS Vita (PSP2UPDAT.PUP, PSVUPDAT.PUP…)"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Firmware (*.PUP *.pup)", "Tous les fichiers (*)"]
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
        title: "Ocarina of Time (Switch 2) : son .nup"
        nameFilters: ["Ocarina of Time (*.nup *.nx)", "Tous les fichiers (*)"]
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
                        Text { text: "Retro Switch"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                        Text { text: "v" + app.version; color: c.dim; font.pixelSize: 12 }
                    }
                }
                Repeater {
                    model: [
                        { id: "home", label: "Accueil", glyph: "◆" },
                        { id: "games", label: "Jeux 3DS", glyph: "▲" },
                        { id: "retro", label: "Consoles rétro", glyph: "●" },
                        { id: "rando", label: "Randomizer OoT", glyph: "✦" },
                        { id: "console", label: "Console", glyph: "⇄" },
                        { id: "setup", label: "Prérequis", glyph: "✓" },
                        { id: "settings", label: "Réglages", glyph: "≡" }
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
                        Text { text: "Connexion"; color: c.dim; font.pixelSize: 12 }
                        Text {
                            text: ({ usb: "USB", ftp: "Wi-Fi (FTP)", sd: "Carte SD", folder: "Dossier" })[app.settings.a_link] || "USB"
                            color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold
                        }
                        Text { text: app.linkInfo || "pas encore testée"; color: c.dim; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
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
                        Heading { text: "Bienvenue dans Retro Switch" }
                        Dim {
                            Layout.fillWidth: true
                            text: "Tes jeux 3DS recompilés pour la Switch et la Switch 2, et tes jeux Game Boy, NES, Super Nintendo, Master System, Game Gear et Mega Drive avec leurs émulateurs : tout se range dans un seul menu sur la console, Retro Switch."
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 3
                            columnSpacing: 18
                            rowSpacing: 18
                            Repeater {
                                model: [
                                    { title: "Jeux 3DS", value: app.games.length, sub: "compilés ou prêts à l'être", go: "games", tone: c.red },
                                    { title: "Consoles rétro", value: app.romCount(), sub: "ROM dans ta bibliothèque", go: "retro", tone: "#7C4DFF" },
                                    { title: "Console", value: ({ usb: "USB", ftp: "Wi-Fi", sd: "SD", folder: "Dossier" })[app.settings.a_link] || "USB", sub: "connexion choisie", go: "console", tone: c.accent }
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
                        Text { text: "Pour commencer"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold; Layout.topMargin: 8 }
                        Repeater {
                            model: [
                                { n: "1", t: "Vérifie les prérequis", d: "devkitPro et ses paquets Switch pour compiler les jeux 3DS. Les consoles rétro n'en ont pas besoin.", go: "setup" },
                                { n: "2", t: "Installe le menu sur la console", d: "Ouvre Retro Switch sur la Switch (R en lançant un jeu), branche le câble USB ou choisis le Wi-Fi, puis « Installer le menu ».", go: "console" },
                                { n: "3", t: "Ajoute des jeux", d: "Un dump 3DS à compiler, ou des ROM rétro avec leurs jaquettes et leur émulateur : ils partent sur la console d'un clic.", go: "games" }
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
                                Btn { text: "Ouvrir"; anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter; onClicked: { page = modelData.go; if (page === "setup") app.checkRequirements() } }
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
                        Heading { text: "Jeux 3DS" }
                        RowLayout {
                            spacing: 10
                            Btn { text: "Ajouter des dumps…"; primary: true; onClicked: dumpDlg.open() }
                            Btn { text: "Dossier des jeux"; onClicked: app.openFolder(app.settings.m_games) }
                        }
                        // several games at once: the ticked ones
                        RowLayout {
                            visible: app.games.length > 0
                            spacing: 8
                            Toggle {
                                label: app.selection.length ? app.selection.length + " coché(s)" : "Tout cocher"
                                on: app.selection.length > 0 && app.selection.length === app.games.length
                                onClicked: app.selectAll(!(app.selection.length === app.games.length))
                            }
                            Item { Layout.fillWidth: true }
                            Btn { text: "Compiler"; implicitHeight: 34; enabled: app.selection.length > 0; onClicked: app.buildSelected() }
                            Btn { text: "Envoyer"; implicitHeight: 34; enabled: app.selection.length > 0; onClicked: app.sendSelected() }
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
                                            Text { id: nt; anchors.centerIn: parent; text: "Nouveau dump"; font.pixelSize: 11; color: c.accent }
                                        }
                                        Repeater {
                                            model: gd.modelData.pending ? [] : [{ k: "switch", t: "Switch" }, { k: "switch2", t: "Switch 2" }]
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
                                            Text { id: st; anchors.centerIn: parent; text: "Fichiers 3DS manquants"; font.pixelSize: 11; color: c.warn }
                                        }
                                        Rectangle {
                                            visible: gd.modelData.mods > 0
                                            width: mt.implicitWidth + 14; height: 20; radius: 10; color: Qt.rgba(0.49, 0.3, 1, 0.2)
                                            Text { id: mt; anchors.centerIn: parent; text: gd.modelData.mods + " mod" + (gd.modelData.mods > 1 ? "s" : ""); font.pixelSize: 11; color: "#B39DFF" }
                                        }
                                    }
                                }
                            }
                            Dim {
                                anchors.centerIn: parent
                                width: parent.width - 40
                                horizontalAlignment: Text.AlignHCenter
                                visible: app.games.length === 0
                                text: "Aucun jeu pour l'instant.\nAjoute les dumps de tes jeux 3DS (.3ds, .cci, .cia) : un ou plusieurs à la fois."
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
                            text: "Choisis un jeu à gauche, ou ajoute des dumps."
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
                                    Text { text: detail.info ? (detail.info.name || "Jeu sans nom") : ""; color: c.text; font.pixelSize: 24; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                    Dim { text: detail.info ? (detail.info.publisher || "") : "" }
                                    Dim { text: detail.info ? ("Title ID " + (detail.info.title_id || "?") + " · games/" + detail.info.key) : ""; font.family: "monospace"; font.pixelSize: 12 }
                                    Text {
                                        visible: detail.isDump
                                        text: detail.info && detail.info.error ? ("⚠ " + detail.info.error) : (detail.info && detail.info.encrypted ? "Dump chiffré : tes clés 3DS (boot9.bin, seeddb.bin) le déchiffrent" : "Nouveau dump : il sera extrait puis compilé")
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
                                        text: "Ce jeu a besoin des fichiers système de la 3DS (" + (detail.info && detail.info.missing_sys && detail.info.missing_sys.indexOf("0004009b00010202") >= 0 ? "données Mii" : "archives système") + ") : sans eux il s'arrête au démarrage. Importe-les depuis le dossier d'Azahar ou de Citra, celui de l'ancienne version 3Dii U, ou ta 3DS (GodMode9 : CTRNAND/title), puis renvoie le jeu."
                                    }
                                    Btn { text: "Importer…"; onClicked: { pickDirDlg.key = "sysarc"; pickDirDlg.open() } }
                                }
                            }
                            Card {
                                Layout.fillWidth: true
                                implicitHeight: tcol.implicitHeight + 40
                                ColumnLayout {
                                    id: tcol
                                    x: 20; y: 20; width: parent.width - 40
                                    spacing: 12
                                    Text { text: "Pour quelle console ?"; color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                                    Row {
                                        spacing: 10
                                        Repeater {
                                            model: [{ k: "switch", t: "Switch" }, { k: "switch2", t: "Switch 2" }, { k: "both", t: "Les deux" }]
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
                                            text: "Le kit Switch 2 (ounce-devkit) n'est pas encore sur ce PC : il faut l'installer une fois pour compiler pour la Switch 2."
                                        }
                                        Btn { text: "Installer le kit Switch 2"; implicitHeight: 34; onClicked: app.installOunce() }
                                    }
                                    Toggle { label: "L'envoyer à la console une fois compilé"; on: app.settings.a_send_after === true; onClicked: app.set("a_send_after", !on) }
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
                                        Text { text: "Mods"; color: c.text; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                        Btn { text: "Fichiers…"; implicitHeight: 34; onClicked: modFileDlg.open() }
                                        Btn { text: "Dossier…"; implicitHeight: 34; onClicked: modDirDlg.open() }
                                        Btn { text: "Depuis Azahar/Citra"; implicitHeight: 34; onClicked: app.importEmuMod(selectedGame) }
                                    }
                                    Dim {
                                        visible: detail.mods.length === 0
                                        Layout.fillWidth: true
                                        font.pixelSize: 12
                                        text: "Mods au format de Luma (un dossier avec romfs/, code.ips ou code.bps, exheader.bin), patchs .ips/.bps, archives .zip, et packs de textures (Citra/Azahar). Ce qui se compile dans le jeu demande son dump ; les packs de textures vont sur la carte. Un randomizer (OoT3D Randomizer…) : lance son .3dsx dans Azahar, génère une graine, puis « Depuis Azahar/Citra »."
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
                                                Btn { text: "Retirer"; implicitHeight: 30; onClicked: { app.removeMod(selectedGame, modelData.path); detail.modStamp++ } }
                                            }
                                        }
                                    }
                                }
                                Connections { target: app; function onChanged() { detail.modStamp++ } }
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 10
                                Btn { text: "Compiler"; primary: true; onClicked: app.buildGame(selectedGame) }
                                Btn { visible: !detail.isDump; text: "Envoyer à la console"; onClicked: app.sendGame(selectedGame) }
                                Btn { visible: !detail.isDump; text: "Code manquant (console)"; onClicked: app.missingCode(selectedGame) }
                                Btn { visible: !detail.isDump; text: "Log de la console"; onClicked: { app.gameLog(selectedGame); logOpen = true } }
                                Btn { visible: !detail.isDump; text: "Le .nro (sur ce PC)"; onClicked: app.openCardFolder(selectedGame) }
                                Btn { visible: !detail.isDump; text: "Dossier du jeu"; onClicked: app.openGameFolder(selectedGame) }
                                Btn { visible: detail.isDump; text: "Retirer de la liste"; onClicked: app.forgetPending(selectedGame) }
                            }
                            Dim {
                                Layout.fillWidth: true
                                text: "La première compilation d'un jeu prend du temps (la traduction de tout son code). Pour plusieurs jeux d'un coup, coche-les à gauche : ils passent l'un après l'autre, et un échec n'arrête pas les suivants. Si un jeu s'arrête sur la console, « Code manquant » lit ce qui lui a manqué et le recompile ; en attendant, ce code est interprété."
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
                    Heading { text: "Consoles rétro"; Layout.leftMargin: 36 }
                    Item { height: 4 }
                    Section {
                        title: "CONSOLE"
                        tone: "#00C3E3"
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: app.systems.filter(x => !x.port)
                                delegate: Pill { required property var modelData; label: modelData.name; tone: modelData.color; on: retroSys === modelData.id; onClicked: retroSys = modelData.id }
                            }
                        }
                    }
                    // the ports: games remade to run as programs of their own (one tab for them all in the menu: « Portages »)
                    Section {
                        title: "PORTAGES"
                        tone: "#F5A524"
                        Dim {
                            Layout.fillWidth: true; font.pixelSize: 13; wrapMode: Text.WordWrap
                            text: "Des jeux refaits pour tourner sur la console comme un programme à eux (Switch 2, kaiHEN). Il leur faut ta propre copie du jeu ; le menu les range dans l'onglet « Portages »."
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: app.systems.filter(x => x.port)
                                delegate: Pill { required property var modelData; label: modelData.name; tone: modelData.color; on: retroSys === modelData.id; onClicked: retroSys = modelData.id }
                            }
                        }
                    }
                    Section {
                        title: "SUR LE PC : TA BIBLIOTHÈQUE"
                        tone: "#A78BFA"
                        Flow {  // (to the next line when the window is too narrow for them all)
                            Layout.fillWidth: true
                            spacing: 10
                            Btn { visible: retroSys !== "mugen"; text: curSys && curSys.port ? "Ajouter ton disque…" : "Ajouter des ROM…"; primary: true; onClicked: romDlg.open() }
                            Btn { visible: retroSys === "mugen"; text: "Ajouter un pack (dossier)…"; primary: true; onClicked: mugenDirDlg.open() }
                            Btn { visible: retroSys === "mugen"; text: "Pack en .zip…"; onClicked: mugenZipDlg.open() }
                            Btn {
                                text: "Jaquettes"; onClicked: app.fetchCovers(retroSys)
                                ToolTip.text: "Celles de Skraper d'abord (s'il est passé sur ce dossier), puis celles de libretro pour les jeux sans jaquette"
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                primary: true
                                text: "Tout envoyer (images et manuels)"; onClicked: { app.sendAllPictures(); logOpen = true }
                                ToolTip.text: "Pour toutes les consoles qui ont des jeux : reprend ce que Skraper a fait (jaquettes, dos, tranches, supports, logos, captures, infos, et GameTDB pour la Switch), l'envoie à la console, puis les manuels. Les ROM ne sont pas renvoyées."
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                text: "Images de Skraper"; onClicked: app.scraperCovers()
                                ToolTip.text: "Reprend pour toutes les consoles ce que Skraper a mis dans la bibliothèque : boîtes (devant, dos, tranche), supports, logos, captures, et les infos de gamelist.xml"
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                                text: sys && sys.appName ? "Installer " + sys.appName : "Installer l'émulateur"; onClicked: app.installCore(retroSys)
                            }
                            Repeater {  // (the emulators of their own that can take this console's games: chosen in the menu's Réglages)
                                model: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i].alts; return [] }
                                delegate: Btn {
                                    required property var modelData
                                    text: "Installer " + modelData.name; onClicked: { app.installApp(modelData.id); logOpen = true }
                                    ToolTip.text: modelData.id === "dusklight-nx2" ? "L'autre portage Switch 2 de Twilight Princess (Pyro1992) : mods, 120 Hz. Même place que Dusklight : il le remplace"
                                              : modelData.id === "n-launcher" ? "N Launcher (Switch 2, kaiHEN), à la place de NX2 BreRun : dans le menu, − sur l'onglet Switch 2 → Lanceur"
                                                  : modelData.name + " (Switch 2, kaiHEN), à la place de RetroArch : dans le menu, − sur l'onglet de la console → Émulateur"
                                    ToolTip.visible: hovered; ToolTip.delay: 400
                                }
                            }
                            Btn {
                                property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                                visible: sys !== null && (sys.alts.length > 0 || sys.app !== "")
                                text: "Installer depuis un .nro…"; onClicked: nroDlg.open()
                                ToolTip.text: "Le .nro d'un émulateur que tu as déjà (mGBA NX2 n'en publie pas sur GitHub) : mis là où le menu le cherche"
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: retroSys === "vita"
                                text: "Firmware Vita"; onClicked: { app.vitaFirmware([]); logOpen = true }
                                ToolTip.text: "Télécharge sur le PC les trois fichiers du firmware chez Sony (≈ 320 Mo, une fois) et les met dans /switch/vita3k/install/ : la console reste hors ligne"
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                visible: retroSys === "vita"
                                text: "Mes .PUP…"; onClicked: firmDlg.open()
                                ToolTip.text: "Les fichiers .PUP du firmware que tu as déjà (reconnus à leur taille et leur SHA-256)"
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Btn {
                                property var sys: { for (var i = 0; i < app.systems.length; i++) if (app.systems[i].id === retroSys) return app.systems[i]; return null }
                                visible: sys !== null && sys.bios !== ""
                                text: retroSys === "ps2" ? "BIOS PS2…" : retroSys === "wiiu" ? "Clés Wii U (keys.txt)…" : "BIOS (facultatif)…"; onClicked: biosDlg.open()
                            }
                            Btn { visible: retroSys === "switch"; text: "Sauvegarde Switch 1…"; onClicked: savePop.openIt() }
                            Btn {
                                visible: retroSys === "switch"; text: "Base GameTDB…"; onClicked: gametdbDlg.open()
                                ToolTip.visible: hovered; ToolTip.delay: 400
                                ToolTip.text: "Si GameTDB refuse le téléchargement de l'app : télécharge switchtdb.zip avec ton navigateur (www.gametdb.com → Switch → Downloads) et choisis-le ici"
                            }
                            Btn { text: "Vérifier les émulateurs"; onClicked: { app.checkEmulators(); logOpen = true } }
                            Btn { text: "Dossier"; onClicked: app.openRomFolder(retroSys) }
                            Item { Layout.fillWidth: true }
                            // the console's picture in the menu's column: RetroArch's icon, or one of the player's (the Switch's dumps:
                            // two tabs in the menu, Switch and Switch 2, each its own)
                            Repeater {
                                model: retroSys === "switch" ? [{id: "switch", name: "de la Switch"}, {id: "switch2", name: "de la Switch 2"}]
                                       : curSys && curSys.port ? [{id: retroSys, name: "de l'onglet Portages"}]
                                                             : [{id: retroSys, name: "de la console"}]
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
                                        text: "Image " + modelData.name + "…"
                                        onClicked: { consolePicDlg.target = modelData.id; consolePicDlg.open() }
                                        ToolTip.text: "Son image dans la colonne du menu de la Switch (celle de Retro Switch au départ). Clic droit : remettre celle de Retro Switch"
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
                                        text: "Fond d'écran…"
                                        onClicked: { bgDlg.target = modelData.id; bgDlg.open() }
                                        ToolTip.text: "L'image derrière les jeux de cet onglet dans le menu (1280×720, recadrée ; celle de Retro Switch au départ). Clic droit : remettre celle de Retro Switch"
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
                            text: sys && sys.port ? ("Ton disque : " + sys.discName + ", en " + sys.exts + " (un autre jeu va dans sa console, lu dedans) · le portage : " + sys.appName +
                                         ", sur Switch 2 avec kaiHEN : « Installer " + sys.appName + " » le met sur la carte (ou l'autre version, Dusklight NX2, à sa place) · sur la console : " + sys.card +
                                         " (à côté du portage) · le menu Retro Switch, onglet Portages, le lance sur ton disque · son premier démarrage prépare ses shaders (environ 18 minutes, une fois)")
                                : sys && sys.app === "brerun" ? ("Tes dumps " + sys.exts + " (et les parties .001, .002… de 7-Zip) · lancés par NX2 BreRun, sur Switch 2 avec kaiHEN : « Installer NX2 BreRun » le met sur la carte · sur la console : " + sys.card +
                                         " · « Jaquettes » : les boîtes de GameTDB (devant, dos, tranche, et ses infos), sinon les images de l'eShop (titledb), trouvées par le nom ou le title id [0100…] du fichier · l'onglet Switch du menu Retro Switch ouvre BreRun, où tu choisis le jeu · gros fichiers : la carte dans le PC (connexion SD) va le plus vite")
                                : sys && sys.app === "sw2ps2" ? ("Fichiers " + sys.exts + " (et les .iso découpés en .001, .002…) · émulateur : SW2PS2, programme à part, sur Switch 2 avec kaiHEN : « Installer SW2PS2 » le met dans /switch/sw2ps2/ · " +
                                         "ton BIOS PS2 (un dump de ta console) : « BIOS… », il va dans /bios/ps2/ · sur la console : " + sys.card + " · le menu Retro Switch lance le jeu choisi directement · gros fichiers : la carte dans le PC (connexion SD) va le plus vite")
                                : sys && sys.app === "ppsspp" ? ("Fichiers " + sys.exts + " · émulateur : PPSSPP, programme à part (ppsspp-nx : " +
                                         (app.settings.a_target === "switch2" ? "PPSSPP-NX2 pour Switch 2" : "PPSSPP pour Switch") +
                                         ") : « Installer PPSSPP » le met dans /switch/ppsspp-nx/ · sur la console : " + sys.card +
                                         " (sa propre bibliothèque) · aucun BIOS à fournir · le menu Retro Switch lance le jeu choisi directement · un .iso de PS2 donné ici va dans PlayStation 2 (lu dedans)")
                                : sys && sys.app === "vita3k" ? ("Paquets " + sys.exts + " · émulateur : Vita3K, programme à part (Vita3K-nx) : « Installer Vita3K » le met dans /switch/vita3k/ · " +
                                         "« Firmware Vita » met le firmware de Sony sur la carte (à installer une fois dans Vita3K : Firmware → fichiers locaux) · " +
                                         "les paquets vont dans " + sys.card + " : dans Vita3K, Fichiers → ce dossier → le jeu → Installer · " +
                                         "ensuite le menu Retro Switch montre les jeux installés et les lance directement · un .pkg demande aussi sa licence (zRIF), un .vpk non")
                                : sys && sys.app === "dolphin" ? ("Fichiers " + sys.exts + " · émulateur : Dolphin, programme à part (" +
                                         (app.settings.a_target === "switch2" ? "dolphin-nx2 pour Switch 2, avec kaiHEN" : "dolphin-nx pour Switch, ou dolphin-nx2 pour une carte de Switch 2") +
                                         ") : « Installer Dolphin » le met dans /switch/dolphin/ · sur la console : " + sys.card +
                                         " · le menu Retro Switch lance le jeu choisi directement · bien plus fluide sur Switch 2 · gros fichiers : la carte dans le PC (connexion SD) va le plus vite")
                                : sys ? ("Fichiers " + sys.exts + " · émulateur : " + sys.core +
                                         (app.settings.a_target === "switch2" ? " (RetroArch pour Switch 2, retroarch-s2)" : " (RetroArch, téléchargé chez libretro)") +
                                         (sys.heavy && app.settings.a_target !== "switch2" ? " · console exigeante : bien plus fluide sur Switch 2" : "") +
                                         " · sur la console : " + sys.card +
                                         (retroSys === "psx" ? " · un jeu sur plusieurs CD (« (Disc 1) », « (Disc 2) »…) devient une seule entrée ; un .cue amène ses .bin" : "")) : ""
                        }
                    }
                    Section {
                        title: "SUR LA CONSOLE"
                        tone: "#3DDC84"
                        // the card: what it holds of these games, and what to send (all, or the games ticked)
                        Flow {
                            Layout.fillWidth: true
                            spacing: 10
                            property var info: { app.games; romGrid.stamp; return app.cardInfo(retroSys) }
                            Btn {
                                text: "Voir ce qui est sur la console"
                                onClicked: app.checkCard(retroSys)
                                ToolTip.text: "Lit la carte par la connexion choisie (USB avec Retro Switch ou NS2xUSBDirect, FTP, ou la carte dans le PC) et marque les jeux déjà dessus"
                                ToolTip.visible: hovered; ToolTip.delay: 400
                            }
                            Dim {
                                height: 36; verticalAlignment: Text.AlignVCenter
                                font.pixelSize: 12
                                color: parent.info.error ? c.warn : c.dim
                                text: parent.info.error ? ("Carte illisible : " + parent.info.error)
                                    : parent.info.checked ? ("✓ " + parent.info.ok + " sur " + (romGrid.count - (parent.info.only || 0)) + " déjà sur la console" + (parent.info.other ? " · " + parent.info.other + " à renvoyer (incomplet ou différent)" : "") + (parent.info.only ? " · " + parent.info.only + " sur la console seulement" : "") + " · vu à " + parent.info.when)
                                    : "Pas encore regardé"
                            }
                            Item { Layout.fillWidth: true }
                            Text { text: "Cocher :"; color: c.dim; font.pixelSize: 12; height: 34; verticalAlignment: Text.AlignVCenter }
                            Btn { text: "Absents"; implicitHeight: 32; enabled: parent.info.checked; onClicked: pickWhere(romGrid.model, function (r) { return r.onCard !== "ok" && r.onCard !== "only" }) }
                            Btn { text: "Tous"; implicitHeight: 32; onClicked: pickWhere(romGrid.model, function (r) { return r.onCard !== "only" }) }
                            Btn { text: "Aucun"; implicitHeight: 32; enabled: pickedCount > 0; onClicked: pickWhere([], function (r) { return false }) }
                            Btn {
                                primary: pickedCount > 0
                                enabled: pickedCount > 0
                                text: "Envoyer la sélection (" + pickedCount + ")"
                                onClicked: { app.sendSomeRoms(retroSys, Object.keys(picked)); pickWhere([], function (r) { return false }) }
                            }
                            Btn { text: "Envoyer tout"; onClicked: app.sendRoms(retroSys) }
                            Btn { text: "Envoyer les jaquettes"; onClicked: app.sendCovers(retroSys) }
                            Btn {
                                text: "Envoyer les manuels"; onClicked: app.sendManuals(retroSys)
                                ToolTip.visible: hovered; ToolTip.delay: 400
                                ToolTip.text: "Les manuels que Skraper a mis dans la bibliothèque (media/manual/, PDF) : l'app en fait des pages, lisibles sur la console (X sur un jeu, puis Manuel)"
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
                                    text: modelData.onCard === "ok" ? "✓ sur la console · " + modelData.sizeText : modelData.onCard === "other" ? "⚠ à renvoyer · " + modelData.sizeText
                                          : modelData.onCard === "only" ? "▣ sur la console seulement · " + modelData.sizeText : modelData.sizeText
                                    color: modelData.onCard === "ok" ? c.ok : modelData.onCard === "other" ? c.warn : modelData.onCard === "only" ? c.accent : c.dim; font.pixelSize: 11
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
                                    Text { id: mt; anchors.centerIn: parent; text: modelData.mods > 0 ? modelData.mods + (modelData.mods > 1 ? " mods" : " mod") : "Mods…"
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
                                    MenuItem { visible: modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: picked[modelData.file] ? "Décocher" : "Cocher pour l'envoi"; onTriggered: togglePick(modelData.file) }
                                    MenuItem { visible: modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: "Envoyer ce jeu seulement"; onTriggered: app.sendSomeRoms(retroSys, [modelData.file]) }
                                    MenuItem { visible: modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: "Choisir la jaquette…"; onTriggered: coverPop.openFor(modelData) }
                                    MenuItem { visible: retroSys === "switch" && modelData.onCard !== "only"; height: visible ? implicitHeight : 0; text: "Mods…"; onTriggered: swModPop.openFor(modelData) }
                                    MenuItem { visible: modelData.onCard === "only"; height: visible ? implicitHeight : 0; text: "Copier sur le PC"; onTriggered: app.copyFromCard(retroSys, modelData.file) }
                                    MenuItem { text: modelData.onCard === "only" ? "Supprimer de la console…" : "Supprimer (PC et console)…"; onTriggered: removePop.openFor(modelData) }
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
                                    Text { id: ct; anchors.centerIn: parent; text: "Choisir la jaquette"; color: c.accent; font.pixelSize: 11 }
                                }
                            }
                        }
                        Dim {
                            anchors.centerIn: parent
                            visible: romGrid.count === 0
                            horizontalAlignment: Text.AlignHCenter
                            text: curSys && curSys.port ? "Pas encore ton disque : il faut " + curSys.discName + ".\n« Ajouter ton disque… » le copie dans ta bibliothèque ; « Envoyer tout » le met sur la carte, à côté du portage."
                                  : "Aucune ROM pour cette console.\n« Ajouter des ROM… » les copie dans ta bibliothèque ; « Envoyer tout » les met sur la carte."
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
                            Heading { text: "Randomizer Ocarina of Time" }
                            Dim {
                                Layout.fillWidth: true
                                text: "Le remake Switch 2 avec ses objets mélangés selon tes options. OOTRR (github.com/ootrando/ootrr) fait la seed et son mod à partir de ton .nup ; Retro Switch met le mod sur la console à la place de l'ancien, et garde chaque seed sur ce PC pour la remettre plus tard."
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
                                        text: randoPage.rv.loading ? "Chargement d'OOTRR et de ses options…" : randoPage.rv.error ? "OOTRR n'a pas pu être chargé" : "Les options d'OOTRR ne sont pas encore chargées"
                                        color: randoPage.rv.error && !randoPage.rv.loading ? c.warn : c.text; font.pixelSize: 16; font.weight: Font.DemiBold
                                    }
                                    Dim {
                                        Layout.fillWidth: true
                                        text: randoPage.rv.loading ? "La première fois, OOTRR est téléchargé depuis sa page GitHub et vérifié (SHA-256) : il faut Internet sur le PC, pas sur la console."
                                                                   : (randoPage.rv.error || "")
                                    }
                                    Btn { visible: !randoPage.rv.loading; text: "Charger les options"; primary: true; onClicked: app.randoLoad(true) }
                                }
                            }
                            Text { visible: randoPage.rv.ready; text: "Préréglages"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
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
                                    return randoPage.rv.preset === "" ? "Réglages importés d'un code." : ""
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
                                    placeholderText: "Nom de mon préréglage"; placeholderTextColor: c.dim
                                    text: (randoPage.rv.preset || "").indexOf("perso:") === 0 ? randoPage.rv.preset.substring(6) : ""
                                    background: Rectangle { radius: 10; color: c.bg; border.color: presetName.activeFocus ? c.accent : c.line }
                                    onAccepted: app.randoSavePreset(text)
                                }
                                Btn { text: "Enregistrer mes réglages"; enabled: presetName.text.trim() !== ""; onClicked: app.randoSavePreset(presetName.text) }
                                Btn {
                                    visible: (randoPage.rv.preset || "").indexOf("perso:") === 0
                                    text: "Supprimer ce préréglage"
                                    onClicked: app.randoDeletePreset(randoPage.rv.preset)
                                }
                            }
                            Toggle {
                                visible: randoPage.rv.ready
                                label: "Montrer aussi les options avancées"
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
                                                        label: opt.modelData.value ? "Oui" : "Non"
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
                                                            return opt.modelData.times ? Number(v / opt.modelData.times).toLocaleString(Qt.locale("fr_FR"), "f", v % opt.modelData.times ? 2 : 0) + " ×" : String(v)
                                                        }
                                                        valueFromText: function (text, locale) {
                                                            if (opt.modelData.min_label && text === opt.modelData.min_label) return from
                                                            var x = Number(String(text).replace("×", "").replace(",", ".").trim())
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
                                                            ToolTip.text: modelData.ok ? modelData.tip : ("Pas possible : " + modelData.why)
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
                                                    placeholderText: "Un emplacement par ligne, avec le nom qu'OOTRR lui donne (ex. KF Midos Top Left Chest)"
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
                                    title: "Couleur"
                                    onAccepted: app.randoPartColor(looks.picking, "" + selectedColor.toString().substring(0, 7))
                                }
                                ColumnLayout {
                                    id: lkCol
                                    x: 20; y: 18; width: parent.width - 40
                                    spacing: 14
                                    ColumnLayout {
                                        spacing: 2
                                        Layout.fillWidth: true
                                        Text { text: "Apparence de Link"; color: c.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                                        Dim { Layout.fillWidth: true; font.pixelSize: 13; text: "Les couleurs des tuniques, de l'équipement, des cheveux, de Navi… sont mises dans le mod. Elles ne changent pas la seed : « Couleurs » sur une seed refait son mod avec celles d'ici." }
                                    }
                                    Flow {
                                        Layout.fillWidth: true
                                        spacing: 8
                                        Repeater {
                                            model: [{ k: "off", t: "Couleurs d'origine" }, { k: "random", t: "Tout au hasard" }, { k: "shared", t: "Une teinte au hasard" }, { k: "custom", t: "Je choisis" }]
                                            delegate: Pill { required property var modelData; label: modelData.t; on: looks.cos.colors === modelData.k; implicitHeight: 32; onClicked: app.randoColors(modelData.k) }
                                        }
                                    }
                                    Dim {
                                        Layout.fillWidth: true; font.pixelSize: 12
                                        text: looks.cos.colors === "off" ? "Link garde ses couleurs." :
                                              looks.cos.colors === "random" ? "Chaque partie prend une couleur au hasard, sauf celles choisies ci-dessous." :
                                              looks.cos.colors === "shared" ? "Une teinte au hasard, chaque partie dans une nuance d'elle, sauf celles choisies ci-dessous." :
                                              "Seules les parties choisies ci-dessous changent."
                                    }
                                    Dim { visible: looks.cos.colors !== "off" && looks.parts.length === 0; Layout.fillWidth: true; color: c.warn; text: "Cette version d'OOTRR ne donne pas la liste des parties : « Recharger » les options." }
                                    Toggle { visible: looks.cos.colors !== "off" && looks.parts.length > 0; label: "Montrer le détail (tissage, cordons, bordures…)"; on: looks.detail; onClicked: looks.detail = !looks.detail }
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
                                                        ToolTip.text: "Clic : choisir la couleur · clic droit : d'origine, au hasard, ou comme le reste"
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
                                        MenuItem { text: "Choisir une couleur…"; onTriggered: { looks.picking = partMenu.part; colorDlg.open() } }
                                        MenuItem { text: "Garder la couleur d'origine"; onTriggered: app.randoPartColor(partMenu.part, "original") }
                                        MenuItem { text: "Au hasard"; onTriggered: app.randoPartColor(partMenu.part, "random") }
                                        MenuItem { text: "Comme le reste (pas de choix)"; onTriggered: app.randoPartColor(partMenu.part, "") }
                                    }
                                    Btn { visible: looks.cos.colors !== "off" && Object.keys(looks.cos.parts || {}).length > 0; text: "Effacer mes choix de couleurs"; onClicked: app.randoClearColors() }
                                    Toggle { label: "Ligne « Randomizer » sous le logo du titre (pour voir que le mod est chargé)"; on: looks.cos.title_logo !== false; onClicked: app.randoTitleLogo(looks.cos.title_logo === false) }
                                }
                            }
                            Dim {
                                visible: randoPage.rv.ready && randoPage.rv.english > 0
                                Layout.fillWidth: true; font.pixelSize: 12
                                text: randoPage.rv.english + " texte(s) d'une version plus récente d'OOTRR restent en anglais."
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
                                Text { text: "Le jeu"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 12
                                    color: randoPage.rv.game ? c.ok : c.warn
                                    text: randoPage.rv.game ? ("✓ " + randoPage.rv.game.split(/[\\/]/).pop() + (randoPage.rv.update ? "\n+ " + randoPage.rv.update.split(/[\\/]/).pop() : ""))
                                                            : (randoPage.rv.gameError || "")
                                }
                                Btn { text: "Choisir le .nup du jeu…"; onClicked: ootDlg.open() }
                                Rectangle { Layout.fillWidth: true; height: 1; color: c.line }
                                Text { text: "Nouvelle seed"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Text { text: "Texte de la seed (vide : au hasard)"; color: c.dim; font.pixelSize: 12 }
                                TextField {
                                    Layout.fillWidth: true
                                    text: randoPage.rv.seed || ""
                                    color: c.text; font.pixelSize: 14
                                    placeholderText: "au hasard"; placeholderTextColor: c.dim
                                    background: Rectangle { radius: 10; color: c.bg; border.color: parent.activeFocus ? c.accent : c.line }
                                    onEditingFinished: app.randoOption("seed", text)
                                }
                                Toggle { label: "Garder la solution (spoiler) sur ce PC"; on: !!randoPage.rv.spoiler; onClicked: app.randoOption("spoiler", !randoPage.rv.spoiler) }
                                Toggle { label: "Seed de course (pas de solution)"; on: !!randoPage.rv.race; onClicked: app.randoOption("race", !randoPage.rv.race) }
                                Btn {
                                    Layout.fillWidth: true
                                    primary: true
                                    enabled: randoPage.rv.ready && !!randoPage.rv.game
                                    text: "Créer la seed et l'installer"
                                    onClicked: { app.randoMake(true); logOpen = true }
                                }
                                Btn {
                                    Layout.fillWidth: true
                                    enabled: randoPage.rv.ready && !!randoPage.rv.game
                                    text: "Créer sans l'envoyer"
                                    onClicked: { app.randoMake(false); logOpen = true }
                                }
                                Text { text: "Code des réglages (pour les partager)"; color: c.dim; font.pixelSize: 12 }
                                TextField {
                                    id: codeField
                                    Layout.fillWidth: true
                                    color: c.text; font.pixelSize: 12
                                    placeholderText: "colle un code ici pour l'importer"; placeholderTextColor: c.dim
                                    background: Rectangle { radius: 10; color: c.bg; border.color: codeField.activeFocus ? c.accent : c.line }
                                }
                                RowLayout {
                                    spacing: 8
                                    Btn { text: "Obtenir le code"; enabled: randoPage.rv.ready; onClicked: { codeField.text = app.randoString(); codeField.selectAll(); codeField.copy() } }
                                    Btn { text: "Importer"; enabled: randoPage.rv.ready && codeField.text !== ""; onClicked: app.randoImport(codeField.text) }
                                }
                                Rectangle { Layout.fillWidth: true; height: 1; color: c.line }
                                Text { text: "Mes seeds (" + (randoPage.rv.history || []).length + ")"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim { visible: (randoPage.rv.history || []).length === 0; Layout.fillWidth: true; font.pixelSize: 12; text: "Aucune pour l'instant. Chaque seed créée reste ici : la console n'en a qu'une, les autres attendent sur ce PC." }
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
                                                Text { visible: sd.modelData.current; text: "Sur la console"; color: c.accent; font.pixelSize: 12 }
                                            }
                                            Dim {
                                                Layout.fillWidth: true; font.pixelSize: 11
                                                text: sd.modelData.date + (sd.modelData.race ? " · course" : "") + (sd.modelData.look ? " · " + sd.modelData.look : "") + (sd.modelData.built ? "" : " · mod refait à l'installation")
                                            }
                                            RowLayout {
                                                spacing: 6
                                                Btn { visible: !sd.modelData.current; text: "Installer"; implicitHeight: 32; onClicked: { app.randoInstall(sd.modelData.id); logOpen = true } }
                                                Btn {
                                                    text: "Couleurs"; implicitHeight: 32; onClicked: { app.randoRecolor(sd.modelData.id); logOpen = true }
                                                    ToolTip.text: "Refait le mod de cette seed avec l'apparence choisie à gauche, et le met sur la console (la seed ne change pas)"
                                                    ToolTip.visible: hovered; ToolTip.delay: 400
                                                }
                                                Btn { text: sd.modelData.spoiler_file ? "Solution" : "Dossier"; implicitHeight: 32; onClicked: app.randoOpen(sd.modelData.id) }
                                                Btn { visible: !sd.modelData.current; text: "✕"; implicitHeight: 32; onClicked: app.randoForget(sd.modelData.id) }
                                            }
                                        }
                                    }
                                }
                                Btn { visible: !!randoPage.rv.current; text: "Retirer le randomizer de la console"; onClicked: { app.randoUninstall(); logOpen = true } }
                                Btn {
                                    text: "Journaux de NX2 BreRun"; onClicked: { app.randoBrerunLogs(); logOpen = true }
                                    ToolTip.text: "Copie depuis la console ce que NX2 BreRun a noté au dernier lancement du jeu (mods appliqués, erreurs, plantage)"
                                    ToolTip.visible: hovered; ToolTip.delay: 400
                                }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 12
                                    text: "Sur la Switch 2 : dans NX2 BreRun, Y sur Ocarina of Time → Mods : le pack « OOTRR » doit être sur On. Au lancement, la ligne « Randomizer » sous le logo montre que le mod est chargé. Commence une nouvelle partie pour chaque seed. Il faut la version 1.1.1 du jeu."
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
                        Heading { text: "Console" }
                        Dim { Layout.fillWidth: true; text: "Sur la Switch, ouvre Retro Switch (en maintenant R au lancement d'un jeu, pour avoir toute la mémoire). Tant qu'il est à l'écran, la carte SD est joignable par câble USB et par Wi-Fi." }
                        Row {
                            spacing: 10
                            Repeater {
                                model: [{ k: "usb", t: "USB" }, { k: "ftp", t: "Wi-Fi (FTP)" }, { k: "sd", t: "Carte SD sur ce PC" }, { k: "folder", t: "Dossier" }]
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
                                    text: "Branche la Switch au PC avec un câble USB-C : elle apparaît comme un téléphone (MTP), sans pilote à installer. Windows uniquement."
                                }
                                RowLayout {
                                    visible: app.settings.a_link === "ftp"
                                    spacing: 12
                                    Field { label: "Adresse de la console (affichée en bas du menu)"; key: "ftp_host"; folder: false }
                                    Field { label: "Port"; key: "ftp_port"; folder: false; Layout.preferredWidth: 120; Layout.fillWidth: false }
                                }
                                Field { visible: app.settings.a_link === "sd"; label: "La carte SD de la Switch (son lecteur)"; key: "m_sd" }
                                Field { visible: app.settings.a_link === "folder"; label: "Un dossier rangé comme la carte, à copier plus tard"; key: "m_dest" }
                                RowLayout {
                                    spacing: 10
                                    Btn { text: "Tester la connexion"; onClicked: app.testLink() }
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
                                    Text { text: "Le menu Retro Switch"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Dim { Layout.fillWidth: true; text: "Tous tes jeux, console par console, sur la Switch : /switch/retro-switch.nro. La première fois, copie-le sur la carte SD (ou par le FTP du menu Homebrew)."; font.pixelSize: 13 }
                                }
                                Btn { text: "Installer le menu"; primary: true; onClicked: app.installLauncher() }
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
                                Text { text: "Thèmes du menu"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 13
                                    text: "Le menu garde son look, « Retro Switch ». Un thème de Recalbox (son dossier, ou son .zip) peut s'y ajouter : l'app en traduit les images et les logos des consoles et leurs fonds. Sur la Switch : Réglages (−) → Toutes les consoles → « Thème du menu »."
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
                                            text: modelData.logos + " logos · " + modelData.consoles + " images de console · " + modelData.backgrounds + " fonds"
                                        }
                                        Btn { text: "Retirer"; implicitHeight: 30; onClicked: app.removeTheme(modelData.id) }
                                    }
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Btn { text: "Importer un thème (dossier)…"; onClicked: themeDirDlg.open() }
                                    Btn { text: "Importer un thème (.zip)…"; onClicked: themeZipDlg.open() }
                                    Btn { text: "Envoyer les thèmes"; enabled: app.menuThemes.length > 0; onClicked: { app.sendThemes(); logOpen = true } }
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
                                Text { text: "Collections du menu"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 13; wrapMode: Text.WordWrap
                                    text: "Les collections se font sur la Switch (B → Collections). « Lire les collections » les prend sur la console ; une image pour chacune s'affiche dans la colonne du menu, à côté de son nom, et un fond d'écran derrière ses jeux. Clic droit sur un bouton : retirer."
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
                                        Dim { text: modelData.rules + " règle(s)"; font.pixelSize: 12 }
                                        Btn {
                                            text: "Image…"; implicitHeight: 30
                                            onClicked: { colPicDlg.target = modelData.id; colPicDlg.open() }
                                            MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: app.setCollectionPicture(modelData.id, "") }
                                        }
                                        Image {
                                            source: modelData.background; visible: source != ""; cache: false
                                            Layout.preferredHeight: 30; Layout.preferredWidth: 53; fillMode: Image.PreserveAspectCrop; smooth: true
                                        }
                                        Btn {
                                            text: "Fond d'écran…"; implicitHeight: 30
                                            onClicked: { bgDlg.target = modelData.id; bgDlg.open() }
                                            MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: app.setBackground(modelData.id, "") }
                                        }
                                    }
                                }
                                Dim { visible: app.collections.length === 0; text: "Pas encore lues (ou aucune sur la console)."; font.pixelSize: 13 }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Btn { text: "Lire les collections"; primary: true; onClicked: { app.readCollections(); logOpen = true } }
                                    Btn { text: "Envoyer les images"; enabled: app.collections.length > 0; onClicked: { app.sendCollectionPictures(); logOpen = true } }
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
                                Text { text: "Musique du menu"; color: c.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Dim {
                                    Layout.fillWidth: true; font.pixelSize: 13
                                    text: "Des MP3, OGG ou WAV, joués l'un après l'autre derrière le menu : ceux d'une console sur son onglet, sinon ceux pour toutes. Sur la Switch : Réglages (−) → Toutes les consoles → « Musique du menu » (allumée ou coupée) et son volume."
                                }
                                RowLayout {
                                    spacing: 10
                                    Dim { text: "Pour :"; font.pixelSize: 13 }
                                    ComboBox {
                                        id: musicTarget
                                        Layout.preferredWidth: 260
                                        model: app.musicTargets
                                        textRole: "name"
                                        onActivated: musicCol.target = app.musicTargets[currentIndex].id
                                    }
                                    Dim { text: musicCol.list.length ? musicCol.list.length + " musique(s)" : "aucune"; font.pixelSize: 13 }
                                }
                                Repeater {
                                    model: musicCol.list
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        spacing: 12
                                        Text { text: "♪ " + modelData.name; color: c.text; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                                        Dim { text: modelData.sizeText; font.pixelSize: 12 }
                                        Btn { text: "Retirer"; implicitHeight: 30; onClicked: app.removeMusic(musicCol.target, modelData.name) }
                                    }
                                }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Btn { text: "Ajouter des musiques…"; primary: true; onClicked: musicDlg.open() }
                                    Btn { text: "Envoyer les musiques"; onClicked: { app.sendMusic(); logOpen = true } }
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
                            Heading { text: "Prérequis"; Layout.fillWidth: true }
                            Btn { text: "Vérifier à nouveau"; onClicked: app.checkRequirements() }
                        }
                        Dim { Layout.fillWidth: true; text: "Ce qu'il faut pour compiler les jeux 3DS. Les consoles rétro n'ont besoin de rien de tout ça." }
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
                                        Text { text: modelData.name + (modelData.optional ? "  (facultatif)" : ""); color: c.text; font.pixelSize: 14; font.weight: Font.DemiBold }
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
                        Heading { text: "Réglages" }
                        Field { label: "Les jeux 3DS extraits (un dossier par jeu)"; key: "m_games" }
                        Field { label: "Dossier de compilation (court : Windows limite les chemins à 260 caractères)"; key: "work" }
                        Field { label: "Ta bibliothèque de ROM rétro"; key: "a_library" }
                        Field { label: "Tes clés 3DS (boot9.bin, seeddb.bin), pour les dumps chiffrés"; key: "m_3ds_keys" }
                        Field { label: "devkitPro"; key: "devkitpro" }
                        Field { label: "Compilations en parallèle"; key: "m_jobs"; folder: false }
                        Dim { Layout.fillWidth: true; font.pixelSize: 12; text: "Retro Switch réunit 3ds-nx (Olmectron) et 3Dii U Switch, sur le recompilateur 3dsrecomp, sous licence EUPL-1.2. Les émulateurs sont ceux de RetroArch (libretro), téléchargés chez eux. Utilise uniquement tes propres dumps et ROM." }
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
                        Text { text: app.busy ? "En cours" : "Prêt"; color: app.busy ? c.accent : c.dim; font.pixelSize: 13; font.weight: Font.DemiBold }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Text { text: app.progressLabel || "Aucune tâche"; color: c.text; font.pixelSize: 13; elide: Text.ElideRight; Layout.fillWidth: true }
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
                            text: "File (" + app.queue.length + ")"
                            implicitHeight: 34
                            onClicked: queuePop.open()
                        }
                        Btn { visible: app.busy; text: "Arrêter"; implicitHeight: 34; onClicked: app.stop() }
                        Btn { text: logOpen ? "Masquer le journal" : "Journal"; implicitHeight: 34; onClicked: logOpen = !logOpen }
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

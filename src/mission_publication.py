"""A single private review before a local publication. No writes until Publish."""
from PyQt5.QtCore import Qt, QSignalBlocker
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QTableWidgetItem,
                             QTextBrowser, QVBoxLayout, QWidget)

from mission_catalog import content, resolve
from mission_pilot import classroom_text, live_cue
from mission_views import button, explain, kind_name, row, table, tr


class Publication(QDialog):
    def __init__(self, parent, packet):
        super().__init__(parent)
        self.setWindowTitle(tr('Publier une édition locale','Publish a local edition'))
        self.resize(750,540)
        box = QVBoxLayout(self)
        self.preview = QTextBrowser()
        lines,uses = [],{}
        for i,s in enumerate(packet['steps'],1):
            uses.setdefault(s['activity'],[]).append(str(i))
            lines.extend([f'{i}  ·  {s["title"]}   /   {s["minutes"]} min',s['prompt'],s['support']])
            for x in s['items']:
                role = kind_name(x['role'])
                if 'id' in x:
                    uses.setdefault(x['id'],[]).append(f'{i} · {role}')
                if x['role']=='handout':
                    role += ' · '+kind_name(x['kind'])
                fr,en = x['fr'],x['en']
                if x['role']=='partner':
                    fr,en = live_cue(fr,en)
                elif x['role']=='facilitator':
                    fr,en = classroom_text(fr),classroom_text(en)
                lines.append(role+'   /   '+fr+'   '+en)
            lines.append('')
        self.preview.setPlainText('\n'.join(lines))
        box.addWidget(self.preview,1)
        self.detail = QWidget()
        controls = QVBoxLayout(self.detail)
        controls.setContentsMargins(0,0,0,0)
        self.table = table([tr('Étape','Step'),tr('Texte','Text'),tr('Relu','Reviewed'),
                            tr('Droits','Rights')],1)
        self.table.setColumnWidth(0,180)
        self.table.setRowCount(len(uses))
        self.originals,previews = [],[]
        for i,(rid,labels) in enumerate(uses.items()):
            resource = resolve(parent.db,rid)
            self.originals.append(resource)
            previews.append('\n'.join(filter(None,[resource.key,resource.source_state,*content(parent.db,resource)])))
            for j,label in enumerate([', '.join(labels),resource.fr,'','']):
                item = QTableWidgetItem(label)
                item.setToolTip(label)
                if j>=2:
                    checked = resource.state=='approved' if j==2 else resource.cleared
                    item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
                self.table.setItem(i,j,item)
        controls.addWidget(self.table,1)
        text = QTextBrowser()
        text.setMaximumHeight(125)
        controls.addWidget(text)
        self.table.currentCellChanged.connect(lambda i,*args:text.setPlainText(previews[i]))
        self.table.setCurrentCell(0,1)
        self.detail.hide()
        box.addWidget(self.detail,1)
        self.master = QCheckBox(tr('J’ai vérifié les textes, les rôles et les droits de diffusion.',
                                   'I reviewed the wording, roles and distribution rights.'))
        explain(self.master,'Cocher les deux colonnes de la liste pour toutes les ressources de cette leçon.',
                'Check both columns for every resource used in this lesson. Changes take effect on publication.')
        self.checklist = button(self,tr('Liste de contrôle','Checklist'),self.toggle_list)
        self.checklist.setCheckable(True)
        row(box,self.master,None,self.checklist)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.publish = buttons.addButton(tr('Publier','Publish'),QDialogButtonBox.AcceptRole)
        self.publish.setEnabled(False)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        box.addWidget(buttons)
        self.master.toggled.connect(self.set_all)
        self.table.itemChanged.connect(self.sync_master)

    def toggle_list(self):
        show = self.checklist.isChecked()
        self.detail.setVisible(show)
        self.preview.setVisible(not show)
        self.checklist.setText(tr('Aperçu','Preview') if show else tr('Liste de contrôle','Checklist'))

    def boxes(self):
        for i in range(self.table.rowCount()):
            for j in (2,3):
                yield self.table.item(i,j)

    def set_all(self, checked):
        with QSignalBlocker(self.table):
            for item in self.boxes():
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.publish.setEnabled(checked)

    def sync_master(self):
        checked = all(item.checkState()==Qt.Checked for item in self.boxes())
        with QSignalBlocker(self.master):
            self.master.setChecked(checked)
        self.publish.setEnabled(checked)

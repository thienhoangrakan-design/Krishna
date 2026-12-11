const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('krishnaBridge', Object.freeze({
  getConfig: () => ipcRenderer.invoke('krishna:get-config'),
  startLlm: () => ipcRenderer.invoke('krishna:start-llm'),
  toggleAlwaysOnTop: () => ipcRenderer.invoke('krishna:toggle-pin'),
  setMascotMode: (enable) => ipcRenderer.invoke('krishna:set-mascot-mode', Boolean(enable)),
  windowControl: (action) => ipcRenderer.invoke('krishna:window-control', action),
  pickVrmFile: () => ipcRenderer.invoke('krishna:pick-vrm'),
  pickKnowledgeFile: () => ipcRenderer.invoke('krishna:pick-knowledge'),
}));

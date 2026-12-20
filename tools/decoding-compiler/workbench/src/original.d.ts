// Classic scripts shared by the live Relay dock and the self-contained HTML viewer.
declare const S: any,
  VIEWS: any,
  TOOLS: any,
  RelayCore: any,
  WIDGETS: any,
  DOCS: any,
  GLYPH: any,
  VIEWNAME: any,
  EXPORTS: any,
  AG: any
declare const h: any,
  openTab: any,
  tabFor: any,
  mkChat: any,
  mkTile: any,
  mkSplit: any,
  renderDock: any,
  renderSidebar: any,
  renderSidebarList: any
declare const initHeader: any,
  setSidebar: any,
  narrow: any,
  openPalette: any,
  closeMenu: any,
  emit: any,
  logEv: any
declare const toast: any,
  touch: any,
  bump: any,
  uid: any,
  openMenu: any,
  workspaceSnapshot: any,
  runInWorker: any,
  saveFile: any,
  renderPart: any
declare const curParts: any, partsText: any, docMarkdown: any, analyzeImage: any, statsYaml: any
declare function on(name: string, fn: (v?: any) => void): () => void
declare function diffLines(a: string, b: string): string[][]
declare function hl(code: string, lang: string): string
declare function exportMenuFor(tab: { view: string }, anchor: HTMLElement): void
declare function metricExports(report: object, panels: object[], turn: object): object[]
declare function exportMetricPanel(anchor: HTMLElement, panel: object, mode: string, call?: string): void

declare const CHAT_API: string;
declare const API: string;

declare const marked: {
  parse(text: string, options?: { breaks?: boolean; gfm?: boolean }): string;
};

declare const cytoscape: {
  (options: CytoscapeOptions): CytoscapeInstance;
  use(plugin: unknown): void;
};

declare const cytoscapeDagre: unknown;

interface CytoscapeOptions {
  container: HTMLElement | null;
  style?: CytoscapeStylesheet[];
  layout?: { name: string };
  minZoom?: number;
  maxZoom?: number;
  wheelSensitivity?: number;
}

interface CytoscapeStylesheet {
  selector: string;
  style: Record<string, unknown>;
}

interface CytoscapePosition {
  x: number;
  y: number;
}

interface CytoscapeInstance {
  elements(): { remove(): void };
  add(elements: CytoscapeElement[]): void;
  layout(options: Record<string, unknown>): { run(): void };
  zoom(options?: { level: number; renderedPosition: CytoscapePosition }): number;
  width(): number;
  height(): number;
  fit(eles?: unknown, padding?: number): void;
  resize(): void;
}

interface CytoscapeElement {
  group: 'nodes' | 'edges';
  data: Record<string, string>;
}

interface GraphNode {
  name: string;
  type: 'chance' | 'decision' | 'utility';
  states?: string[];
}

interface GraphArc {
  from: string;
  to: string;
}

interface ParentAssignment {
  0: string;
  1: string;
}

interface CptEntry {
  parents_assignment: [string, string][];
  probabilities: Record<string, number>;
}

interface UtilityEntry {
  assignment: [string, string][];
  value: number;
}

interface Graph {
  nodes: GraphNode[];
  arcs?: GraphArc[];
  cpts?: Record<string, CptEntry[]>;
  utilities?: Record<string, UtilityEntry[]>;
}

interface ToolAction {
  tool: string;
  result: Record<string, unknown> & { error?: string };
}

interface StreamCtx {
  msg: HTMLElement;
  toggle: HTMLElement;
  toggleRow: HTMLElement;
  actionsList: HTMLElement;
  content: HTMLElement;
  actions: ToolAction[];
}

interface PolicyEntry {
  parents: Record<string, string>;
  optimal: string;
}

interface MeuResponse {
  meu: number;
  optimal_decisions?: Record<string, PolicyEntry[]>;
  detail?: string;
}

interface ChatModule {
  send(): Promise<void>;
  clearHistory(): Promise<void>;
}

interface NumericalModule {
  render(graph: Graph | null): void;
  computeMEU(): Promise<void>;
}

interface VisualModule {
  render(graph: Graph | null): void;
  zoomIn(): void;
  zoomOut(): void;
  fit(): void;
  resize(): void;
}

// Chat, Numerical, Visual are defined in their respective .ts files

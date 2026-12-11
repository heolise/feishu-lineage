import { useMemo } from 'react'
import type { CSSProperties } from 'react'
import {
  Background,
  BackgroundVariant,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import type { Analysis, Column, Role, Sheet } from '../types'
import { ROLE_COLOR, ROLE_LABEL, sheetColor } from '../theme'

const NODE_W = 184
const NODE_H = 82
const LANE_LABEL_W = 120
const RANK_GAP = 54
const LANE_NODE_GAP = 14
const LANE_PAD_Y = 12
const LANE_GAP = 36
const PAD_X = 20
const PAD_Y = 16

type Meta = {
  sheet: string
  column: Column
  id: string
  role: Role
  dynamic: boolean
  color: string
}

type Lane = {
  sheet: Sheet
  byRank: Map<number, Meta[]>
  height: number
}

type FieldData = {
  sheet: string
  letter: string
  name: string
  role: Role
  selected: boolean
  dynamic: boolean
  sheetColor: string
}

type LaneLabelData = {
  title: string
  count: number
  color: string
}

function FieldNode({ data }: NodeProps<Node<FieldData>>) {
  const roleColor = ROLE_COLOR[data.role]
  return (
    <div
      className={`field-node${data.selected ? ' selected' : ''}`}
      style={{ borderLeftColor: roleColor }}
    >
      <Handle type="target" position={Position.Left} className="field-handle" />
      <Handle type="source" position={Position.Right} className="field-handle" />
      <div className="field-node-top">
        <span className="field-letter" style={{ background: roleColor }}>
          {data.letter}
        </span>
        <span
          className="sheet-pill"
          style={{
            color: data.sheetColor,
            background: `${data.sheetColor}12`,
            borderColor: `${data.sheetColor}30`,
          }}
        >
          {data.sheet}
        </span>
      </div>
      <div className="field-name" title={data.name}>
        {data.name}
      </div>
      <div className="field-node-bottom">
        <span className="field-role" style={{ color: roleColor }}>
          {ROLE_LABEL[data.role]}
        </span>
        {data.dynamic ? <span className="field-dynamic">动态</span> : null}
      </div>
    </div>
  )
}

function LaneLabelNode({ data }: NodeProps<Node<LaneLabelData>>) {
  return (
    <div className="lane-label" style={{ borderLeftColor: data.color }}>
      <span className="lane-label-dot" style={{ background: data.color }} />
      <span className="lane-label-title">{data.title}</span>
      <span className="lane-label-count">{data.count} 列</span>
    </div>
  )
}

const nodeTypes = { field: FieldNode, laneLabel: LaneLabelNode }

function rankX(rank: number): number {
  return LANE_LABEL_W + rank * (NODE_W + RANK_GAP)
}

function buildGraph(analysis: Analysis, selected: Set<string>) {
  const orderedSheets = [...analysis.sheets].sort(
    (a, b) =>
      (a.cross_sheet_edges || []).length -
      (b.cross_sheet_edges || []).length,
  )
  const colorIndexOf = new Map(orderedSheets.map((s, i) => [s.title, i]))

  const metas: Meta[] = []
  for (const sheet of orderedSheets) {
    for (const col of sheet.columns) {
      if (col.role === 'empty') continue
      metas.push({
        sheet: sheet.title,
        column: col,
        id: `${sheet.title}!${col.letter}`,
        role: col.role as Role,
        dynamic: (col.patterns || []).some((p) => p.dynamic),
        color: sheetColor(colorIndexOf.get(sheet.title) ?? 0),
      })
    }
  }

  const pairs: { source: string; target: string; cross: boolean }[] = []
  const seen = new Set<string>()
  for (const sheet of analysis.sheets) {
    for (const e of sheet.edges || []) {
      const source = `${e.to_sheet}!${e.to_col}`
      const target = `${e.from_sheet}!${e.from_col}`
      if (source === target) continue
      const key = `${source}->${target}`
      if (seen.has(key)) continue
      seen.add(key)
      pairs.push({ source, target, cross: e.to_sheet !== e.from_sheet })
    }
  }

  const hasEdge = new Set<string>()
  for (const p of pairs) {
    hasEdge.add(p.source)
    hasEdge.add(p.target)
  }

  // Longest-path ranks across all sheets, so columns from different sheets
  // that are at the same computation stage line up vertically.
  const indegree = new Map<string, number>()
  const outgoing = new Map<string, string[]>()
  for (const m of metas) {
    indegree.set(m.id, 0)
    outgoing.set(m.id, [])
  }
  for (const p of pairs) {
    if (!indegree.has(p.source) || !indegree.has(p.target)) continue
    indegree.set(p.target, (indegree.get(p.target) || 0) + 1)
    outgoing.get(p.source)!.push(p.target)
  }

  const rank = new Map<string, number>()
  for (const m of metas) rank.set(m.id, 0)
  const queue = metas.filter((m) => (indegree.get(m.id) || 0) === 0).map((m) => m.id)
  const processed = new Set<string>()
  let head = 0
  while (head < queue.length) {
    const id = queue[head++]
    processed.add(id)
    const base = rank.get(id) || 0
    for (const next of outgoing.get(id) || []) {
      rank.set(next, Math.max(rank.get(next) || 0, base + 1))
      indegree.set(next, (indegree.get(next) || 1) - 1)
      if (indegree.get(next) === 0) queue.push(next)
    }
  }

  let maxRank = Math.max(0, ...Array.from(rank.values()))
  for (const m of metas) {
    if (!processed.has(m.id)) {
      maxRank += 1
      rank.set(m.id, maxRank)
    }
  }

  // Formula/mixed columns that never participate in an edge are put in a
  // dedicated "untraced" lane, instead of stretching the main diagram.
  const untraced = new Set(
    metas
      .filter(
        (m) =>
          (m.role === 'formula' || m.role === 'mixed') && !hasEdge.has(m.id),
      )
      .map((m) => m.id),
  )

  const bySheet = new Map<string, Meta[]>()
  for (const m of metas) {
    if (untraced.has(m.id)) continue
    const arr = bySheet.get(m.sheet) || []
    arr.push(m)
    bySheet.set(m.sheet, arr)
  }

  const lanes: Lane[] = []
  for (const sheet of orderedSheets) {
    const items = bySheet.get(sheet.title) || []
    if (!items.length) continue
    const byRank = new Map<number, Meta[]>()
    for (const m of items) {
      const r = rank.get(m.id) || 0
      const arr = byRank.get(r) || []
      arr.push(m)
      byRank.set(r, arr)
    }
    let rows = 1
    for (const arr of byRank.values()) {
      arr.sort((a, b) => a.column.letter.localeCompare(b.column.letter))
      rows = Math.max(rows, arr.length)
    }
    lanes.push({
      sheet,
      byRank,
      height:
        LANE_PAD_Y * 2 + rows * NODE_H + Math.max(0, rows - 1) * LANE_NODE_GAP,
    })
  }

  const nodes: Node[] = []
  const edges: Edge[] = pairs.map((p) => ({
    id: `${p.source}->${p.target}`,
    source: p.source,
    target: p.target,
    type: 'smoothstep',
    pathOptions: { borderRadius: 12 },
    animated: false,
    style: {
      stroke: p.cross ? '#7e22ce' : '#8a8175',
      strokeWidth: p.cross ? 1.8 : 1.6,
      strokeDasharray: p.cross ? '6 4' : undefined,
    },
    markerEnd: {
      type: MarkerType.ArrowClosed,
      color: p.cross ? '#7e22ce' : '#8a8175',
    },
  }))

  let laneTop = PAD_Y
  let delayIndex = 0
  let maxX = LANE_LABEL_W
  let maxY = PAD_Y

  function addField(meta: Meta, x: number, y: number) {
    nodes.push({
      id: meta.id,
      type: 'field',
      position: { x, y },
      data: {
        sheet: meta.sheet,
        letter: meta.column.letter,
        name: meta.column.name,
        role: meta.role,
        selected: selected.has(meta.id),
        dynamic: meta.dynamic,
        sheetColor: meta.color,
      },
      draggable: false,
      selectable: false,
      style: {
        width: NODE_W,
        height: NODE_H,
        '--node-delay': `${Math.min(delayIndex++ * 22, 380)}ms`,
      } as CSSProperties,
    })
    maxX = Math.max(maxX, x + NODE_W)
    maxY = Math.max(maxY, y + NODE_H)
  }

  function addLaneLabel(
    title: string,
    count: number,
    color: string,
    y: number,
  ) {
    nodes.push({
      id: `lane:${title}`,
      type: 'laneLabel',
      position: { x: 0, y },
      data: { title, count, color },
      draggable: false,
      selectable: false,
      style: { width: LANE_LABEL_W - 16, height: 28 },
    })
  }

  for (const lane of lanes) {
    const color = sheetColor(colorIndexOf.get(lane.sheet.title) ?? 0)
    addLaneLabel(lane.sheet.title, lane.sheet.columns.length, color, laneTop + 4)

    const ranks = Array.from(lane.byRank.keys()).sort((a, b) => a - b)
    for (const r of ranks) {
      const items = lane.byRank.get(r) || []
      items.forEach((meta, index) => {
        const x = rankX(r)
        const y = laneTop + LANE_PAD_Y + index * (NODE_H + LANE_NODE_GAP)
        addField(meta, x, y)
      })
    }
    maxY = Math.max(maxY, laneTop + lane.height)
    laneTop += lane.height + LANE_GAP
  }

  const untracedMetas = metas.filter((m) => untraced.has(m.id))
  if (untracedMetas.length) {
    const height = LANE_PAD_Y * 2 + NODE_H
    addLaneLabel('未解析依赖', untracedMetas.length, '#a8a29e', laneTop + 4)
    untracedMetas.forEach((meta, index) => {
      addField(meta, rankX(index), laneTop + LANE_PAD_Y)
    })
    maxY = Math.max(maxY, laneTop + height)
    laneTop += height + LANE_GAP
  }

  return {
    nodes,
    edges,
    width: maxX + PAD_X,
    height: maxY + PAD_Y,
  }
}

export default function LineageGraph({
  analysis,
  selected,
}: {
  analysis: Analysis
  selected: Set<string>
}) {
  const graph = useMemo(() => buildGraph(analysis, selected), [analysis, selected])

  return (
    <div
      className="graph-canvas"
      style={{ height: Math.max(440, graph.height + 28) }}
    >
      <ReactFlow
        nodes={graph.nodes}
        edges={graph.edges}
        nodeTypes={nodeTypes}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        panOnDrag={false}
        zoomOnScroll={false}
        zoomOnPinch={false}
        zoomOnDoubleClick={false}
        preventScrolling={false}
        fitView
        fitViewOptions={{ padding: 0.04 }}
        proOptions={{ hideAttribution: true }}
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={20}
          size={1.2}
          color="#d8cfbf"
        />
      </ReactFlow>
    </div>
  )
}

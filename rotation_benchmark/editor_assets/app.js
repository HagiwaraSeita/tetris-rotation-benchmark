"use strict";

const $ = id => document.getElementById(id);
const SVG_NS = "http://www.w3.org/2000/svg";
const COLORS = { I: "#68d6e8", O: "#f4d76e", T: "#b99aee", S: "#77d7a2", Z: "#f17a8d", J: "#7d9feb", L: "#f2ad62" };
const ORIENTATIONS = ["0", "R", "2", "L"];
const MARGIN = 2;
let data, index = 0, candidate, history = [], pending = false;

function caseAt() { return data.cases[index]; }
function targetOrientation() { return (caseAt().orientation + data.directions[caseAt().direction] + 4) % 4; }
function layout(orientation) { return data.layouts[caseAt().piece][orientation]; }
function anchorFor(cells, orientation) {
  const target = layout(orientation);
  return {
    x: Math.min(...cells.map(cell => cell[0])) - Math.min(...target.map(cell => cell[0])),
    y: Math.min(...cells.map(cell => cell[1])) - Math.min(...target.map(cell => cell[1])),
  };
}
function previewCells() {
  if (candidate.noRotation) return caseAt().cells.map(cell => [...cell]);
  return layout(candidate.orientation).map(([x, y]) => [candidate.x + x, candidate.y + y]);
}
function initialCandidate() {
  return { ...anchorFor(caseAt().cells, caseAt().orientation), orientation: caseAt().orientation, noRotation: false };
}
function labelCandidate(label) {
  if (label.cells === null) return { ...initialCandidate(), noRotation: true };
  return { ...anchorFor(label.cells, targetOrientation()), orientation: targetOrientation(), noRotation: false };
}
function blocked([x, y], board = caseAt().board) {
  return y < 0 || y >= board.length || x < 0 || x >= board[y].length || board[y][x] !== ".";
}
function checkCandidate() {
  if (candidate.noRotation) return { valid: true, text: "回転なし", detail: "回転が成立しない、または回転しない結果が望ましいケースです。" };
  if (previewCells().some(cell => blocked(cell))) return { valid: false, text: "衝突あり", detail: "壁・床・固定ブロックとの衝突があります。W/A/S/D で調整してください。" };
  if (candidate.orientation !== targetOrientation()) return { valid: false, text: "向き未一致", detail: `要求された向き ${ORIENTATIONS[targetOrientation()]} に回転してください。` };
  return { valid: true, text: "確定可能", detail: "Enter で正解を保存して次へ。複数の正解を登録する場合は Shift+Enter。" };
}
function svgElement(tag, attrs) {
  const element = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, String(value));
  return element;
}
function svgCell(svg, x, y, fill, extra = {}) {
  svg.append(svgElement("rect", {
    x: x + 0.065, y: y + 0.065, width: .87, height: .87, rx: .07, fill,
    stroke: "#0b1925", "stroke-width": .045, ...extra,
  }));
}
function drawBoard(container, cells, mode) {
  const item = caseAt(), board = item.board, width = board[0].length, height = board.length;
  const svg = svgElement("svg", {
    viewBox: `${-MARGIN - .13} ${-MARGIN - .13} ${width + 2 * MARGIN + .26} ${height + 2 * MARGIN + .26}`,
    role: "img",
    "aria-label": mode === "source" ? "回転前の盤面" : "編集中の回転結果",
  });
  const title = svgElement("title", {});
  title.textContent = `${item.piece}: ${cells.map(cell => `(${cell.join(",")})`).join(" ")}`;
  svg.append(title);
  // Outside-board margin makes temporary invalid placements visible.
  svg.append(svgElement("rect", {x: -MARGIN, y: -MARGIN, width: width + MARGIN*2, height: height + MARGIN*2, rx: .15, fill: "#111a27"}));
  svg.append(svgElement("rect", {x: 0, y: 0, width, height, fill: "#0c1825"}));
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      svg.append(svgElement("rect", {x, y, width: 1, height: 1, fill: "none", stroke: "#2c3e53", "stroke-width": .025}));
      if (board[y][x] !== ".") svgCell(svg, x, y, "#8896a9", {stroke: "#a8b5c8", "stroke-width": .04});
    }
  }
  svg.append(svgElement("rect", {x: 0, y: 0, width, height, fill: "none", stroke: "#7f95af", "stroke-width": .12}));
  if (mode === "target" && !candidate.noRotation) {
    for (const [x, y] of item.cells) svgCell(svg, x, y, "none", {stroke: "#7b8da5", "stroke-width": .045, "stroke-dasharray": ".16 .10", opacity: .7});
  }
  for (const [x, y] of cells) {
    const collision = mode === "target" && !candidate.noRotation && blocked([x, y]);
    const color = collision ? "#cf576c" : COLORS[item.piece] || "#67c6bc";
    svgCell(svg, x, y, color, {stroke: collision ? "#ffd0d1" : "#cbe5f3", "stroke-width": collision ? .08 : .035, opacity: candidate.noRotation && mode === "target" ? .64 : 1});
    svg.append(svgElement("path", {d: `M${x+.17} ${y+.29} V${y+.17} H${x+.81}`, fill: "none", stroke: "#ffffff", opacity: .35, "stroke-width": .045, "stroke-linecap": "round"}));
  }
  for (const [x, y, label] of [[-.34, -.2, "0"], [width-.5, -.25, String(width-1)], [-.4, height-.3, String(height-1)]]) {
    const marker = svgElement("text", {x, y, "font-size": .25, fill: "#9aaec4", "text-anchor": "middle", "font-family": "monospace"});
    marker.textContent = label;
    svg.append(marker);
  }
  container.replaceChildren(svg);
}
function setStatus(message, error = false) {
  $("save-status").textContent = message;
  $("save-status").classList.toggle("error", error);
}
function setMessage(message, kind = "") {
  $("message").textContent = message;
  $("message").className = "message" + (kind ? ` ${kind}` : "");
}
function directionText(direction) {
  const step = data.directions[direction];
  return step === 1 ? "CW（右90°）" : step === -1 ? "CCW（左90°）" : "180°";
}
function render() {
  const item = caseAt(), orientation = targetOrientation(), validation = checkCandidate();
  const labels = item.expected || [], complete = data.cases.filter(row => (row.expected || []).length > 0).length;
  $("dataset").textContent = data.dataset;
  $("case-progress").textContent = `ケース ${index + 1} / ${data.cases.length}`;
  $("completion").textContent = `入力済み ${complete} / ${data.cases.length}`;
  $("progress-bar").max = data.cases.length;
  $("progress-bar").value = complete;
  $("case-id").textContent = item.id;
  $("piece-badge").textContent = `${item.piece} ミノ`;
  $("piece-badge").style.setProperty("--piece-color", COLORS[item.piece] || "#67c6bc");
  $("orientation-badge").textContent = `向き ${ORIENTATIONS[item.orientation]} → ${ORIENTATIONS[orientation]}`;
  $("direction-badge").textContent = directionText(item.direction);
  $("transition-icon").textContent = data.directions[item.direction] === -1 ? "↺" : "↻";
  $("transition-name").textContent = item.direction;
  $("answer-instructions").textContent = candidate.noRotation ? "入力状態のまま、回転なしで確定" : "自由に移動して回転後の形を選ぶ";
  $("validity").textContent = validation.text;
  $("validity").classList.toggle("invalid", !validation.valid);
  $("answer-orientation").textContent = candidate.noRotation ? "回転しない" : `現在の向き ${ORIENTATIONS[candidate.orientation]} / 目標 ${ORIENTATIONS[orientation]}`;
  const cells = previewCells();
  $("answer-coordinate").textContent = `左上 (${Math.min(...cells.map(cell => cell[0]))}, ${Math.min(...cells.map(cell => cell[1]))})`;
  drawBoard($("original-board"), item.cells, "source");
  drawBoard($("answer-board"), cells, "target");
  $("label-count").textContent = labels.length;
  const list = $("labels");
  list.replaceChildren();
  if (!labels.length) {
    const empty = document.createElement("p");
    empty.className = "label-empty"; empty.textContent = "まだ正解は登録されていません。";
    list.append(empty);
  }
  labels.forEach((label, i) => {
    const row = document.createElement("div"); row.className = "label-row";
    const position = document.createElement("span");
    position.textContent = `${i+1}. ${label.cells === null ? "回転しない" : label.cells.map(cell => `(${cell.join(",")})`).join(" ")}`;
    const state = document.createElement("small"); state.textContent = i < data.base_counts[index] ? "既存" : "追加";
    row.append(position, state); list.append(row);
  });
  $("previous").disabled = pending || index === 0;
  $("next").disabled = pending || index === data.cases.length-1;
  $("save").disabled = pending || !validation.valid;
  $("no-rotation").disabled = pending;
  $("no-rotation").setAttribute("aria-pressed", candidate.noRotation ? "true" : "false");
}
function rememberCursor() {
  try { localStorage.setItem(`rotation-lab/${data.dataset}/case`, caseAt().id); } catch (_) {}
}
function loadCase(nextIndex, explain = true) {
  index = Math.min(data.cases.length - 1, Math.max(0, nextIndex));
  const labels = caseAt().expected || [];
  candidate = labels.length ? labelCandidate(labels[labels.length - 1]) : initialCandidate();
  history = []; rememberCursor(); render();
  if (explain) setMessage(checkCandidate().detail);
}
function navigate(delta) {
  if (pending || index + delta < 0 || index + delta >= data.cases.length) return;
  loadCase(index + delta);
}
function change(update) {
  if (pending) return;
  history.push({...candidate}); if (history.length > 100) history.shift();
  candidate = {...candidate, ...update}; render(); setMessage(checkCandidate().detail);
}
function move(dx, dy) {
  const base = candidate.noRotation ? initialCandidate() : candidate;
  const next = {...base, x: base.x+dx, y: base.y+dy, noRotation: false};
  const nextCells = layout(next.orientation).map(([x, y]) => [x + next.x, y + next.y]);
  const board = caseAt().board;
  if (nextCells.some(([x,y]) => x < -MARGIN || y < -MARGIN || x >= board[0].length+MARGIN || y >= board.length+MARGIN)) return;
  change(next);
}
function turn(delta) {
  const base = candidate.noRotation ? initialCandidate() : candidate;
  // No algorithmic wall-kick: manually translate after rotating the piece.
  change({...base, orientation: (base.orientation + delta + 4) % 4, noRotation: false});
}
function toggleNoRotation() { change({noRotation: !candidate.noRotation}); }
function undo() {
  if (pending || !history.length) return;
  candidate = history.pop(); render(); setMessage(checkCandidate().detail);
}
function reset() { change(initialCandidate()); }
async function postAnswer(action, cells) {
  const response = await fetch("/api/answer", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({id: caseAt().id, action, cells}),
  });
  const value = await response.json();
  if (!response.ok) throw Error(value.error || `HTTP ${response.status}`);
  data.cases[index] = value.case; data.edited_exists = value.edited_exists;
  return value.changed;
}
async function saveAnswer(advance = true) {
  if (pending) return;
  const validation = checkCandidate();
  if (!validation.valid) { setMessage(validation.detail, "error"); return; }
  pending = true; render(); setStatus("保存中…");
  try {
    const id = caseAt().id;
    const changed = await postAnswer("append", candidate.noRotation ? null : previewCells());
    const wasLast = index === data.cases.length - 1;
    if (advance && !wasLast) loadCase(index + 1, false);
    setMessage(`${id}: ${changed ? "正解を保存しました。" : "同じ正解がすでに登録されています。"}${advance && wasLast ? " 最後のケースです。" : ""}`, "success");
    setStatus(data.edited_exists ? "自動保存済み" : "既存データ");
  } catch (error) { setStatus("保存に失敗", true); setMessage(`保存できませんでした。再試行してください。 ${error.message}`, "error"); }
  finally { pending = false; render(); }
}
async function removeLast() {
  if (pending) return;
  if ((caseAt().expected || []).length <= data.base_counts[index]) {
    setMessage("このケースに削除できる追加の正解はありません。元データの正解は保護されています。"); return;
  }
  pending = true; render(); setStatus("保存中…");
  try {
    await postAnswer("remove-last", null); loadCase(index, false);
    setMessage("最後に追加した正解を取り消しました。元の正解は変更していません。", "success"); setStatus("自動保存済み");
  } catch (error) { setStatus("保存に失敗", true); setMessage(`削除できませんでした。 ${error.message}`, "error"); }
  finally { pending = false; render(); }
}
function onKey(event) {
  if (!data || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
  const key = event.key.toLowerCase();
  const moves = {w:[0,-1], a:[-1,0], s:[0,1], d:[1,0], arrowup:[0,-1], arrowdown:[0,1], arrowleft:[-1,0], arrowright:[1,0]};
  const turns = {j:1, l:-1, i:2, e:1, q:-1};
  const commands = {enter: () => saveAnswer(!event.shiftKey), n:toggleNoRotation, u:undo, r:reset,
    p:() => navigate(-1), f:() => navigate(1), pageup:() => navigate(-1), pagedown:() => navigate(1), delete:removeLast, backspace:removeLast};
  if (Object.hasOwn(moves,key)) { event.preventDefault(); move(...moves[key]); }
  else if (Object.hasOwn(turns,key)) { event.preventDefault(); if (!event.repeat) turn(turns[key]); }
  else if (Object.hasOwn(commands,key)) {
    if (key === "enter" && event.target instanceof HTMLElement && ["BUTTON", "A"].includes(event.target.tagName) && !event.shiftKey) return;
    event.preventDefault(); if (!event.repeat) commands[key]();
  }
}
async function init() {
  try {
    const response = await fetch("/api/state");
    if (!response.ok) throw Error(`HTTP ${response.status}`);
    data = await response.json();
    if (!data.cases.length) throw Error("ケースがありません");
    let start = data.cases.findIndex(row => !(row.expected || []).length); if (start < 0) start = 0;
    try {
      const lastId = localStorage.getItem(`rotation-lab/${data.dataset}/case`);
      const lastIndex = data.cases.findIndex(row => row.id === lastId);
      if (lastIndex >= 0) start = lastIndex;
    } catch (_) {}
    $("workspace").hidden = false; setStatus(data.edited_exists ? "自動保存済み" : "編集可能"); loadCase(start);
    $("previous").addEventListener("click", () => navigate(-1));
    $("next").addEventListener("click", () => navigate(1));
    $("save").addEventListener("click", () => saveAnswer());
    $("no-rotation").addEventListener("click", toggleNoRotation);
    document.addEventListener("keydown", onKey);
  } catch (error) {
    $("fatal").hidden = false; $("fatal").textContent = `エディタを開始できませんでした。 ${error.message}`; setStatus("読み込みに失敗", true);
  }
}
init();

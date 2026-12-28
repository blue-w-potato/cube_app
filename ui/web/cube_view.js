// 3D 方塊：給它貼紙和轉動，它就畫出來。不知道時間，也不認識 R、U' 這些記號。

import * as THREE from "three";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import { RoundedBoxGeometry } from "./vendor/three/RoundedBoxGeometry.js";

const STICKER_COLORS = {
  U: "#f4f4f0", R: "#d0202e", F: "#12a150", D: "#ffd21f", L: "#ff7a1a", B: "#1f5fd6",
};
// 每個小方塊長得一樣，共用同一份形狀與材質，切換紀錄時就不必重建
const BODY_SHAPE = new RoundedBoxGeometry(0.98, 0.98, 0.98, 3, 0.08);
const BODY_MATERIAL = new THREE.MeshStandardMaterial({ color: "#17181c", roughness: 0.6 });
const STICKER_SHAPE = new RoundedBoxGeometry(0.84, 0.84, 0.03, 3, 0.015);
const STICKER_MATERIALS = Object.fromEntries(Object.entries(STICKER_COLORS).map(
  ([color, hex]) => [color, new THREE.MeshStandardMaterial({ color: hex, roughness: 0.45 })],
));
// 資料以白色朝上為準；繞前後軸轉半圈，變成黃色朝上、綠色朝前
const FIXED_ROTATION = new THREE.Quaternion(0, 0, 1, 0);
const CORNER_CAMERA = [5, 5, 7.5];            // 從右上方看，看得到三個面
const USER_CAMERA = [0, 5.2, 8.9];            // 從使用者的位置看，和低頭看手上的方塊一樣
const AXES = [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1)];

export class CubeView {
  constructor(container) {
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    this.camera.position.set(...CORNER_CAMERA);
    this.otherCamera = new THREE.Vector3(...USER_CAMERA);      // 另一種視角，切換時互換，各自記得拖曳過的位置
    this.isFollowing = false;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    container.append(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enablePan = false;
    this.controls.minDistance = 6;
    this.controls.maxDistance = 18;
    this.controls.addEventListener("change", () => this.#render());

    this.scene.add(new THREE.AmbientLight("#ffffff", 1.6));
    const light = new THREE.DirectionalLight("#ffffff", 2);
    light.position.set(4, 8, 6);
    this.scene.add(light);

    this.cube = new THREE.Group();
    this.cube.quaternion.copy(FIXED_ROTATION);
    this.scene.add(this.cube);
    this.pieces = [];
    this.turns = [];
    this.turnsApplied = 0;

    new ResizeObserver(() => this.#resize(container)).observe(container);
    this.#resize(container);
  }

  /** stickers 是起始狀態；turns 是之後會發生的每一步。 */
  load(stickers, turns) {
    this.pieces = createPieces(stickers);
    this.cube.clear();
    this.cube.add(...this.pieces.map((piece) => piece.object));
    this.turns = turns;
    this.turnsApplied = 0;
  }

  /** 畫出「已完成 turnsDone 步，下一步轉到 progress」的樣子。 */
  show(turnsDone, progress) {
    if (turnsDone < this.turnsApplied) {        // 倒退：從頭重轉，不必另外保存每一步的狀態
      this.pieces.forEach((piece) => piece.settled.copy(piece.initial));
      this.turnsApplied = 0;
    }
    while (this.turnsApplied < turnsDone) {
      this.#settle(this.turns[this.turnsApplied]);
      this.turnsApplied += 1;
    }

    const moving = progress > 0 ? this.turns[turnsDone] : null;
    const rotation = moving && rotationOf(moving, progress);
    for (const piece of this.pieces) {
      piece.object.matrix.copy(piece.settled);
      if (moving && isInLayers(piece, moving)) piece.object.matrix.premultiply(rotation);
    }
    this.#render();
  }

  /** 整顆轉到這個朝向，從使用者的位置看；null 是固定角度：黃色朝上、綠色朝前，從右上方看。 */
  turnTo(rotation) {
    const wanted = rotation ?? FIXED_ROTATION;
    const isFollowing = rotation !== null;
    if (isFollowing === this.isFollowing && this.cube.quaternion.equals(wanted)) return;
    this.cube.quaternion.copy(wanted);
    if (isFollowing !== this.isFollowing) this.#switchCamera();
    this.isFollowing = isFollowing;
    this.#render();
  }

  /** 讀回目前畫面上每張貼紙的位置，讓測試能和 Python 模型比對。 */
  readStickers() {
    const rounded = (vector) => vector.toArray().map((value) => Math.round(value) + 0);
    return this.pieces.flatMap((piece) => piece.stickers.map(({ normal, color }) => ({
      position: rounded(new THREE.Vector3().setFromMatrixPosition(piece.object.matrix)),
      normal: rounded(new THREE.Vector3(...normal).transformDirection(piece.object.matrix)),
      color,
    })));
  }

  #switchCamera() {
    const current = this.camera.position.clone();
    this.camera.position.copy(this.otherCamera);
    this.otherCamera = current;
    this.controls.update();                 // 讓鏡頭對準方塊，之後的拖曳也從這裡開始
  }

  #settle(turn) {
    const rotation = rotationOf(turn, 1);
    for (const piece of this.pieces) {
      if (!isInLayers(piece, turn)) continue;
      piece.settled.premultiply(rotation);
      // 轉完必定對齊格線，取整數可避免誤差越積越多
      piece.settled.elements = piece.settled.elements.map(Math.round);
    }
  }

  #resize({ clientWidth, clientHeight }) {
    if (!clientWidth || !clientHeight) return;
    this.camera.aspect = clientWidth / clientHeight;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(clientWidth, clientHeight);
    this.#render();
  }

  #render() { this.renderer.render(this.scene, this.camera); }
}

function rotationOf(turn, progress) {
  return new THREE.Matrix4().makeRotationAxis(AXES[turn.axis], (Math.PI / 2) * turn.quarterTurns * progress);
}

function isInLayers(piece, turn) {
  const position = piece.settled.elements.slice(12, 15);    // 矩陣的平移部分就是目前位置
  return turn.layers.includes(position[turn.axis]);
}

/** 把同一個位置的貼紙合成一個小方塊。 */
function createPieces(stickers) {
  const byPosition = Map.groupBy(stickers, ({ position }) => position.join());
  return [...byPosition.values()].map((group) => {
    const initial = new THREE.Matrix4().makeTranslation(...group[0].position);
    const object = createPieceObject(group);
    return { object, stickers: group, initial, settled: initial.clone() };
  });
}

function createPieceObject(stickers) {
  const object = new THREE.Group();
  object.matrixAutoUpdate = false;          // 位置由 show() 直接寫入矩陣
  object.add(new THREE.Mesh(BODY_SHAPE, BODY_MATERIAL));
  for (const { normal, color } of stickers) {
    const sticker = new THREE.Mesh(STICKER_SHAPE, STICKER_MATERIALS[color]);
    const direction = new THREE.Vector3(...normal);
    sticker.position.copy(direction).multiplyScalar(0.49);
    sticker.quaternion.setFromUnitVectors(AXES[2], direction);
    object.add(sticker);
  }
  return object;
}

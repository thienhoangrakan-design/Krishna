import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { VRM, VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';
import { EmotionTag } from '../types';

interface VRMStageProps {
  vrmUrl: string | null;
  emotion: EmotionTag;
  getMouthLevel: () => number;
  speaking: boolean;
  mascotMode?: boolean;
  onAvatarPoke?: () => void;
}

const EMOTION_MAP: Record<EmotionTag, { preset: string; weight: number }> = {
  happy: { preset: 'happy', weight: 0.72 },
  laugh: { preset: 'happy', weight: 0.95 },
  wink: { preset: 'happy', weight: 0.8 },
  gentle: { preset: 'relaxed', weight: 0.65 },
  shy: { preset: 'happy', weight: 0.42 },
  surprised: { preset: 'surprised', weight: 0.75 },
  worried: { preset: 'sad', weight: 0.55 },
  sad: { preset: 'sad', weight: 0.78 },
  firm: { preset: 'angry', weight: 0.55 },
  neutral: { preset: 'neutral', weight: 0.0 },
};

function lerp(cur: number, target: number, alpha: number): number {
  return cur + (target - cur) * alpha;
}

export const VRMStage: React.FC<VRMStageProps> = ({
  vrmUrl,
  emotion,
  getMouthLevel,
  speaking,
  mascotMode = false,
  onAvatarPoke,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const emotionRef = useRef<EmotionTag>(emotion);
  const speakingRef = useRef<boolean>(speaking);
  const mouthFnRef = useRef(getMouthLevel);
  const pokeWinkRef = useRef<number>(0);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  emotionRef.current = emotion;
  speakingRef.current = speaking;
  mouthFnRef.current = getMouthLevel;

  // Trigger a clean single wink ONLY when Krishna explicitly expresses [wink] while NOT mid-speech loop
  useEffect(() => {
    if (emotion === 'wink' && !speaking) {
      pokeWinkRef.current = 0.55;
    }
  }, [emotion, speaking]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const initialW = Math.max(240, container.clientWidth);
    const initialH = Math.max(220, container.clientHeight);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(
      mascotMode ? 26 : 28,
      initialW / initialH,
      0.1,
      40
    );
    camera.position.set(0, 1.38, mascotMode ? 1.55 : 1.85);

    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      premultipliedAlpha: false,
      powerPreference: 'default',
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.setSize(initialW, initialH);
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.NoToneMapping;
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 1.32, 0);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = 0.7;
    controls.maxDistance = 4.2;
    controls.update();

    const ambient = new THREE.AmbientLight(0xffffff, 0.55);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xfff8ee, 1.0);
    keyLight.position.set(1.2, 2.0, 2.2);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x9bb8ff, 0.45);
    rimLight.position.set(-1.6, 1.8, -1.6);
    scene.add(rimLight);

    let currentVrm: VRM | null = null;
    let genericModel: THREE.Object3D | null = null;
    let disposed = false;
    let pointerX = 0;
    let pointerY = 0;

    const onPointerMove = (e: MouseEvent) => {
      const rect = container.getBoundingClientRect();
      pointerX = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
      pointerY = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
    };
    window.addEventListener('mousemove', onPointerMove);

    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));

    if (vrmUrl) {
      setLoading(true);
      setLoadError(null);
      loader.load(
        vrmUrl,
        (gltf) => {
          if (disposed) return;
          const vrm = gltf.userData.vrm as VRM | undefined;
          if (vrm) {
            if (typeof VRMUtils.removeUnnecessaryVertices === 'function') {
              VRMUtils.removeUnnecessaryVertices(gltf.scene);
            }
            if (typeof VRMUtils.rotateVRM0 === 'function') {
              VRMUtils.rotateVRM0(vrm);
            }

            // Natural relaxed standing pose
            const lUpper = vrm.humanoid?.getNormalizedBoneNode('leftUpperArm');
            const rUpper = vrm.humanoid?.getNormalizedBoneNode('rightUpperArm');
            const lLower = vrm.humanoid?.getNormalizedBoneNode('leftLowerArm');
            const rLower = vrm.humanoid?.getNormalizedBoneNode('rightLowerArm');
            if (lUpper) {
              lUpper.rotation.z = 1.18;
              lUpper.rotation.x = 0.08;
            }
            if (rUpper) {
              rUpper.rotation.z = -1.18;
              rUpper.rotation.x = 0.08;
            }
            if (lLower) lLower.rotation.y = 0.12;
            if (rLower) rLower.rotation.y = -0.12;

            scene.add(vrm.scene);
            currentVrm = vrm;

            const headNode = vrm.humanoid?.getNormalizedBoneNode('head');
            if (headNode) {
              const headPos = new THREE.Vector3();
              headNode.getWorldPosition(headPos);
              controls.target.set(0, headPos.y - (mascotMode ? 0.14 : 0.12), 0);
              camera.position.set(0, headPos.y - 0.02, mascotMode ? 1.42 : 1.62);
              controls.update();
            }
          } else {
            const obj = gltf.scene;
            const box = new THREE.Box3().setFromObject(obj);
            const size = new THREE.Vector3();
            const center = new THREE.Vector3();
            box.getSize(size);
            box.getCenter(center);
            const maxDim = Math.max(size.x, size.y, size.z, 0.01);
            const scale = 1.5 / maxDim;
            obj.scale.setScalar(scale);
            obj.position.sub(center.multiplyScalar(scale));
            obj.position.y += 1.2;
            scene.add(obj);
            genericModel = obj;
            controls.target.set(0, 1.2, 0);
            camera.position.set(0, 1.35, 2.2);
            controls.update();
          }
          setLoading(false);
        },
        undefined,
        (err) => {
          if (!disposed) {
            setLoadError(`Không tải được model 3D: ${err instanceof Error ? err.message : 'lỗi file'}`);
            setLoading(false);
          }
        }
      );
    }

    const clock = new THREE.Clock();
    let animId = 0;
    let nextBlinkAt = 2.6;
    let blinkTimer = 0;
    let doubleBlink = false;
    let idleSilentSeconds = 0;
    let nextIdleWinkAt = 28.0 + Math.random() * 18.0;
    let smoothMouth = 0;
    let speechEnergy = 0;

    const animate = () => {
      animId = requestAnimationFrame(animate);
      const delta = Math.min(clock.getDelta(), 0.05);
      const elapsed = clock.elapsedTime;
      const isTalking = speakingRef.current;

      if (currentVrm) {
        const rawMouth = mouthFnRef.current();
        smoothMouth = lerp(smoothMouth, rawMouth, 0.35);
        speechEnergy = lerp(speechEnergy, isTalking ? Math.max(0.28, rawMouth) : 0, 0.08);

        if (isTalking) {
          idleSilentSeconds = 0;
          // Never randomly wink while speaking
          pokeWinkRef.current = 0;
        } else {
          idleSilentSeconds += delta;
        }

        // --- 1. Expressive Torso / Chest / Spine Motion ---
        const spine = currentVrm.humanoid?.getNormalizedBoneNode('spine');
        const chest = currentVrm.humanoid?.getNormalizedBoneNode('chest');
        if (spine) {
          const talkLean = speechEnergy * 0.045;
          const targetSpineX = Math.sin(elapsed * 1.45) * 0.022 + talkLean;
          const targetSpineZ = Math.sin(elapsed * (isTalking ? 1.85 : 0.72)) * (isTalking ? 0.045 : 0.018);
          const targetSpineY = isTalking ? Math.sin(elapsed * 1.15) * 0.055 : Math.sin(elapsed * 0.45) * 0.015;
          spine.rotation.x = lerp(spine.rotation.x, targetSpineX, 0.08);
          spine.rotation.z = lerp(spine.rotation.z, targetSpineZ, 0.08);
          spine.rotation.y = lerp(spine.rotation.y, targetSpineY, 0.08);
        }
        if (chest) {
          const breath = Math.sin(elapsed * 2.1) * 0.018 + speechEnergy * 0.03;
          chest.rotation.x = lerp(chest.rotation.x, breath, 0.1);
        }

        // --- 2. Expressive Head Nods, Tilts & Cursor Tracking ---
        const neck = currentVrm.humanoid?.getNormalizedBoneNode('neck');
        const head = currentVrm.humanoid?.getNormalizedBoneNode('head');
        if (neck) {
          const cursorY = THREE.MathUtils.clamp(pointerX * 0.16, -0.22, 0.22);
          const cursorX = THREE.MathUtils.clamp(pointerY * 0.08, -0.12, 0.12);
          const talkNod = isTalking ? Math.sin(elapsed * 4.4) * (0.04 + speechEnergy * 0.07) : 0;
          const talkTurn = isTalking ? Math.sin(elapsed * 1.7) * 0.09 : 0;
          const talkTilt = isTalking
            ? Math.sin(elapsed * 2.1 + 0.7) * 0.075
            : pokeWinkRef.current > 0
            ? 0.13
            : Math.sin(elapsed * 0.55) * 0.03;

          neck.rotation.y = lerp(neck.rotation.y, cursorY + talkTurn, 0.09);
          neck.rotation.x = lerp(neck.rotation.x, cursorX + talkNod, 0.12);
          neck.rotation.z = lerp(neck.rotation.z, talkTilt, 0.1);
        }
        if (head) {
          const microNod = isTalking ? Math.cos(elapsed * 5.2) * speechEnergy * 0.055 : 0;
          head.rotation.x = lerp(head.rotation.x, microNod, 0.14);
        }

        // --- 3. Procedural Conversational Arm, Shoulder & Hand Gestures while Speaking ---
        const lShoulder = currentVrm.humanoid?.getNormalizedBoneNode('leftShoulder');
        const rShoulder = currentVrm.humanoid?.getNormalizedBoneNode('rightShoulder');
        const lUpper = currentVrm.humanoid?.getNormalizedBoneNode('leftUpperArm');
        const rUpper = currentVrm.humanoid?.getNormalizedBoneNode('rightUpperArm');
        const lLower = currentVrm.humanoid?.getNormalizedBoneNode('leftLowerArm');
        const rLower = currentVrm.humanoid?.getNormalizedBoneNode('rightLowerArm');
        const lHand = currentVrm.humanoid?.getNormalizedBoneNode('leftHand');
        const rHand = currentVrm.humanoid?.getNormalizedBoneNode('rightHand');

        const gestureWaveL = Math.max(0, Math.sin(elapsed * 2.3)) * speechEnergy;
        const gestureWaveR = Math.max(0, Math.sin(elapsed * 2.3 + Math.PI * 0.85)) * speechEnergy;

        if (lShoulder) {
          lShoulder.rotation.z = lerp(lShoulder.rotation.z, -gestureWaveL * 0.08, 0.09);
        }
        if (rShoulder) {
          rShoulder.rotation.z = lerp(rShoulder.rotation.z, gestureWaveR * 0.08, 0.09);
        }
        if (lUpper) {
          const restZ = 1.18 + Math.sin(elapsed * 1.4) * 0.02;
          lUpper.rotation.z = lerp(lUpper.rotation.z, restZ - gestureWaveL * 0.26, 0.08);
          lUpper.rotation.x = lerp(lUpper.rotation.x, 0.08 - gestureWaveL * 0.34, 0.08);
        }
        if (rUpper) {
          const restZ = -1.18 - Math.sin(elapsed * 1.4) * 0.02;
          rUpper.rotation.z = lerp(rUpper.rotation.z, restZ + gestureWaveR * 0.26, 0.08);
          rUpper.rotation.x = lerp(rUpper.rotation.x, 0.08 - gestureWaveR * 0.34, 0.08);
        }
        if (lLower) {
          lLower.rotation.y = lerp(lLower.rotation.y, 0.12 + gestureWaveL * 0.55, 0.1);
          lLower.rotation.z = lerp(lLower.rotation.z, -gestureWaveL * 0.22, 0.1);
        }
        if (rLower) {
          rLower.rotation.y = lerp(rLower.rotation.y, -0.12 - gestureWaveR * 0.55, 0.1);
          rLower.rotation.z = lerp(rLower.rotation.z, gestureWaveR * 0.22, 0.1);
        }
        if (lHand) {
          lHand.rotation.x = lerp(lHand.rotation.x, Math.sin(elapsed * 4.5) * gestureWaveL * 0.22, 0.12);
        }
        if (rHand) {
          rHand.rotation.x = lerp(rHand.rotation.x, Math.cos(elapsed * 4.5) * gestureWaveR * 0.22, 0.12);
        }

        // --- 4. Eyes (Blink & Idle-Only Wink), Emotions & Multi-Viseme Lip-Sync ---
        const em = currentVrm.expressionManager;
        if (em) {
          if (pokeWinkRef.current > 0) {
            pokeWinkRef.current = Math.max(0, pokeWinkRef.current - delta);
          } else if (
            !isTalking &&
            idleSilentSeconds >= nextIdleWinkAt &&
            ['happy', 'laugh', 'wink', 'shy', 'gentle', 'neutral'].includes(emotionRef.current)
          ) {
            // Only wink playfully when idle for a long while
            pokeWinkRef.current = 0.45;
            idleSilentSeconds = 0;
            nextIdleWinkAt = 32.0 + Math.random() * 24.0;
          }

          if (pokeWinkRef.current > 0 && !isTalking) {
            const wPhase = Math.sin(Math.min(1, pokeWinkRef.current / 0.45) * Math.PI);
            em.setValue('blink', 0);
            em.setValue('blinkLeft', Math.min(1, wPhase * 1.15));
            em.setValue('blinkRight', 0);
          } else {
            em.setValue('blinkLeft', 0);
            em.setValue('blinkRight', 0);
            blinkTimer += delta;
            let blinkVal = 0;
            if (blinkTimer >= nextBlinkAt) {
              const phase = (blinkTimer - nextBlinkAt) / 0.14;
              if (phase < 1) {
                blinkVal = Math.sin(phase * Math.PI);
              } else if (doubleBlink && phase >= 1.25 && phase < 2.25) {
                blinkVal = Math.sin((phase - 1.25) * Math.PI);
              } else if (!doubleBlink || phase >= 2.25) {
                blinkTimer = 0;
                doubleBlink = Math.random() < 0.2;
                nextBlinkAt = 2.5 + Math.random() * 3.8;
              }
            }
            em.setValue('blink', blinkVal);
          }

          const target = EMOTION_MAP[emotionRef.current] || EMOTION_MAP.neutral;
          for (const preset of ['happy', 'relaxed', 'surprised', 'sad', 'angry']) {
            const desired =
              pokeWinkRef.current > 0 && !isTalking && preset === 'happy'
                ? Math.max(0.75, target.preset === 'happy' ? target.weight : 0)
                : preset === target.preset
                ? target.weight
                : 0;
            const prev = em.getValue(preset) ?? 0;
            em.setValue(preset, lerp(prev, desired, 0.14));
          }

          // Multi-viseme lip-sync variation (aa, oh, ih, ee) for natural mouth shapes
          const vCycle = Math.sin(elapsed * 7.5);
          em.setValue('aa', smoothMouth * (vCycle > -0.2 ? 0.92 : 0.45));
          em.setValue('oh', smoothMouth * (vCycle < -0.2 ? 0.55 : 0.15));
          em.setValue('ih', smoothMouth * Math.max(0, Math.cos(elapsed * 6.2)) * 0.35);
          em.setValue('ee', smoothMouth * Math.max(0, -Math.cos(elapsed * 5.4)) * 0.25);
        }

        currentVrm.update(delta);
      } else if (genericModel) {
        genericModel.rotation.y = Math.sin(elapsed * 0.6) * 0.18;
      }

      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const onResize = () => {
      if (!container) return;
      const w = Math.max(1, container.clientWidth);
      const h = Math.max(1, container.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', onResize);
    const resizeObserver = new ResizeObserver(onResize);
    resizeObserver.observe(container);
    const syncTimer = window.setTimeout(onResize, 220);

    return () => {
      disposed = true;
      window.clearTimeout(syncTimer);
      cancelAnimationFrame(animId);
      window.removeEventListener('mousemove', onPointerMove);
      window.removeEventListener('resize', onResize);
      resizeObserver.disconnect();
      controls.dispose();
      if (currentVrm) {
        VRMUtils.deepDispose(currentVrm.scene);
      }
      renderer.dispose();
    };
  }, [vrmUrl, mascotMode]);

  const handleClickAvatar = () => {
    if (!speakingRef.current) {
      pokeWinkRef.current = 0.55;
    }
    onAvatarPoke?.();
  };

  return (
    <div
      className={`vrm-stage-wrap ${speaking ? 'speaking' : ''} ${mascotMode ? 'mascot' : ''}`}
      onDoubleClick={handleClickAvatar}
      title="Nháy đúp vào Krishna để chọc ghẹo / nháy mắt 😉"
    >
      <div ref={containerRef} className="vrm-canvas-host" />
      {loading && <div className="vrm-overlay-pill">Đang nạp nhân vật 3D...</div>}
      {loadError && <div className="vrm-overlay-pill error">{loadError}</div>}
      {!vrmUrl && !loading && (
        <div className="vrm-overlay-pill">Chưa chọn model 3D — vào Cài đặt để chọn hoặc nhập .vrm / .glb</div>
      )}
    </div>
  );
};

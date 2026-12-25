# 回転方式の比較

回転後の形状と位置を決め、衝突があればキック候補を順に試す方式がある。候補の有無に加え、試す順序と、最初の回転位置が比較に効く。

| ゲーム・方式 | 回転の実装上の特徴 | 比較したい局面 |
| --- | --- | --- |
| NES版 Tetris（Nintendo Rotation System） | キックなし。回転後の位置で衝突すれば回転できない。 [Nintendo Rotation System](https://harddrop.com/wiki/Nintendo_Rotation_System) | 壁際や積みブロックとの衝突 |
| Segaのアーケード版 | J・L・Tの平らな側が下を向く状態などでNintendo方式と位置合わせが異なる。派生作品によってキックが異なる。 [Sega Rotation](https://harddrop.com/wiki/Sega_Rotation) | 同じ向きに変えても回転後の縦位置が異なる局面 |
| Tetris The Grand Master（ARS） | Sega系を継承。基本回転の後、右1、左1を順に試すルールがあり、ミノや衝突位置による例外がある。TGM3ではI・Tに床キックが加わる。 [ARS](https://harddrop.com/wiki/ARS) | 左右両方に空きがある局面や、床に近いI・T |
| SRS | 90°回転は基本位置と最大4件の代替位置を順に試す。IとJLSTZで別テーブルを使う。 [SRS](https://harddrop.com/wiki/SRS) | 複数候補が通る局面と、I特有のキック |
| TETR.IO（通常設定） | 90°はSRS+を使い、標準SRSとIのキックが異なる。180°には別の候補表がある。 [公式FAQ](https://tetrio.github.io/faq/mechanics.html) · [候補表の解説](https://harddrop.com/wiki/Rotation_System_in_TETR.IO) | Iを左右反転した局面、180°でのみ入れる局面 |

## tetris-ai-advisor

[フロントエンドの回転処理](https://github.com/HagiwaraSeita/tetris-ai-advisor/blob/df8646ee34c8631495f8e24d8cf88a6b82aa19c6/tetris-app/frontend/src/game/gameController.ts#L65)は、IとJLSTZで別のキック表を使い、最初に衝突しない候補を採用する。180°は独自の9候補を使う。配置探索の回転操作には90°のみが登録されている。

[形状・キック表](https://github.com/HagiwaraSeita/tetris-ai-advisor/blob/df8646ee34c8631495f8e24d8cf88a6b82aa19c6/tetris-app/frontend/src/game/pieces.ts)では、Tの状態0から状態1への変化は画面上で反時計回りに見える。ところが `rotateClockwise` は状態を +1 する。標準SRSへの適合性は、関数名で判断せず、障害物のないCW・CCWケースと各向きのキックケースで確認する。比較時は標準SRSと現行advisorを別の実装として扱う。

外部ゲームについては公開仕様・資料の調査段階。作品・バージョン・設定を固定した実機比較と、候補表の再現性検証は未実施。

## 実装した範囲

- **NES版**は[逆アセンブルの向きテーブル](https://github.com/CelestialAmber/TetrisNESDisasm/blob/master/main.asm#L1695-L1717)を参照した。I・S・Zは縦横2状態で、J・L・Tは4状態。Oの占有セルは変わらない。
- **Sega 1988**は[Sega Rotation](https://tetris.wiki/Sega_Rotation)の基準配置と[アーケード版の入力仕様](https://tetris.wiki/Tetris_(Sega))を参照した。時計回り相当の複数入力は評価に含めない。
- **初代TGM**はSega系の基準配置を共有する。基本回転が衝突すると、右1、左1を順に試す。Iはキックせず、J・L・Tの横向きからの回転では最初の衝突が中央列ならキックを行わない。 [ARSの回転と例外](https://www.tetris.wiki/TGM_Rotation)

上記は操作中のミノに対する単発入力のモデル。出現時回転や各作品の盤面上端の内部処理は共通ベンチマークの境界条件に置き換えている。実機との照合は未実施。

## Techmino Rotation System

`techmino-trs` は Techmino 0.17.21 の[キック表](https://github.com/26F-Studio/Techmino/blob/78ac05efba6f53b0be4630ab36d150f109e9b4c1/parts/RSlist.lua#L91)を参照する。SとLは、それぞれZとJの候補を鏡映する。Oは入力履歴のない単発回転として占有セルを維持する。180°と複数入力によるOスピンは対象外。

[Techminoの回転処理](https://github.com/26F-Studio/Techmino/blob/78ac05efba6f53b0be4630ab36d150f109e9b4c1/parts/player/player.lua)に合わせ、残りのロック猶予更新回数 `trs_fresh_time` が0のとき上方向のキックを除く。この項目を省略したケースは、更新猶予が残っている状態として評価する。

## 追加した単発90°回転方式

- **SRS+**（`srs-plus`）は[TETR.IOの公式更新履歴](https://tetr.io/about/patchnotes/)と[公開されているIミノの候補表](https://harddrop.com/wiki/SRS#SRS.2B)に基づく。JLSTZとOは標準SRSを共有する。Techminoの同名方式は候補順が一部異なるため区別する。
- **ARS_Z、ASC、C2、C2_sym、DRS_weak** はTRSと同じTechmino 0.17.21の[固定コミットの回転定義](https://github.com/26F-Studio/Techmino/blob/78ac05efba6f53b0be4630ab36d150f109e9b4c1/parts/RSlist.lua)に基づく。最新mainとはARS_ZやASCの候補表が異なる。再現性のためバージョンを固定。
  - ARS_Z: Z/S/J/L/Tは中心を変更し、I以外は右・左の壁キック、Iは上方向1・2セルのみ。
  - ASC: その場を含む21候補。I・Oの中心は独自。90°単発でもOの位置が変わる場合がある（評価はD1のみ）。
  - C2/C2_sym: 8候補。C2は左優先、C2_symは回転方向で左右優先度を切り替える。上方向のキックなし。
  - DRS_weak: C2_sym型の6候補に、独自回転中心を組み合わせる。
- Techminoの各方式は上方向キックを行うための更新猶予の有無を既存の `trs_fresh_time` で指定できる。回転中心による基本位置の移動とキックは別扱い。出力の `kick` は各方式の基本位置に対する追加移動であり、方式間の絶対位置差ではない。
- BiRSは移動入力依存のため対象外。180°、複数操作、落下・固定処理、実機との照合も対象外。

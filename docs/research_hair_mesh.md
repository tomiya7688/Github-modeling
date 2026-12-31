# アニメ調3D髪メッシュの作り方 調査メモ

注: 出典は実際に本文を読めたページのみ。検索結果のスニペットだけのページ、403/404で読めなかったページは含めない。

## 断面・面の分け方
- 断面は不規則な形より三角形が有効。アニメの平面的な絵に近づき、立体感は出るが写実的になりすぎない。(出典: https://tinakuang.myblog.arts.ac.uk/2024/03/26/3d-character-hair/)
- 作り方は「平面で造形してモディファイアで頭に沿わせる」。Curve / Simple Deform / Lattice で平面を四分の一球状に曲げ、髪束は曲線とラティスで作る。(出典: https://www.blendernation.com/2020/02/01/flat-modeling-anime-hair/ , https://blenderartists.org/t/flat-modeling-anime-toon-hair/1204349)
- トゥーン系の髪は、スパイクを含めトポロジーをきれいに保つのが前提。UVを壊さずに結合する手順が紹介されている。(出典: https://blenderartists.org/t/flat-modeling-anime-toon-hair/1204349)
- 毛先の処理: 各パーツの末端を分割して個別に崩すと、ばらつきが出せる。(出典: https://80.lv/articles/a-closer-look-at-hairstyle-modeling-for-an-anime-like-3d-character)

## 毛先の尖らせ方
- Blender 4.0以降の無料アドオン MT Hair Taper は、長さや形を変えずに幅方向だけを細くする。対象は格子状(縦横の辺列が揃った)メッシュで、末端まで続く横一列の頂点を選ぶ。(出典: https://80.lv/articles/get-this-free-blender-add-on-that-makes-hair-meshes-thinner-at-the-ends)
- 同記事は、毛先が一点に収束するかは述べていない。尖らせるには手動で頂点を寄せる必要がある可能性がある。(同上)
- 三角形が多い、放射状に頂点が流れる、分割が不規則なメッシュは対象外。(同上)

## 束の重ね方と本数
- 髪を複数の層として重ねる例: (1) 頭皮に近い基底層、(2) 中間の短い層で膨らみや跳ね上がりを作る、(3) 最上層で全体のシルエットを決める。前髪の不規則な毛束とポニーテールは別に作る。(出典: https://tinakuang.myblog.arts.ac.uk/2024/03/26/3d-character-hair/)
- 1本あたりの太さは揃えず、太さを変えるとアニメらしい房の見た目になる。(出典: https://arxiv.org/html/2509.21114v1)
- VRoid系の髪は、短い繰り返し単位(1枚のカードあたり20〜60個)を端から端まで繋いで作られる。VRoidに合わせるなら、個々の毛より繰り返し単位で考える方が近い。(出典: https://arxiv.org/html/2509.21114v1)
- 全体の規模の目安: 別記事の作例では、髪パーツ全体で約30,000三角形。(出典: https://80.lv/articles/a-closer-look-at-hairstyle-modeling-for-an-anime-like-3d-character)

## 管に見せないための工夫
- 写実的な均一な太さの髪は管状に見えやすい。アニメ調は太さを変え、房(クラスター)ごとに塊として見せる。(出典: https://arxiv.org/html/2509.21114v1)
- 房同士を独立させ、髪カードが互いにめり込んで一塊にならないようにする。(出典: https://arxiv.org/html/2509.21114v1)
- 断面を円ではなく三角形などにし、面の角で光の折れを作る。(出典: https://tinakuang.myblog.arts.ac.uk/2024/03/26/3d-character-hair/)

## 陰と艶の帯
- 陰と艶の帯の具体的な配置方法は、今回読めたページでは確認できなかった。
- 判明している範囲では、髪の層を分けておくと、層ごとに陰影の帯を別々に置きやすい。(出典: https://tinakuang.myblog.arts.ac.uk/2024/03/26/3d-character-hair/ から推論)

## 未確認・要追加調査
- 本数・カード枚数の目安(検索スニペットにあったが、出典ページが403で本文未確認のため採用しない)。
- MMD/PMXへの書き出しとトゥーン影の設定。今回の調査範囲には含まれない。

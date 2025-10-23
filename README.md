## 生成結果はresults/output/guideline_improved.pdfにあります

![alt text](guildline_pipieline.png)

# 金融庁ガイドライン生成パイプライン

このプロジェクトは、LangGraphを使用した金融庁のガイドライン自動生成パイプラインです。背景データ（金融事故・不祥事、金融イノベーション動向など）に基づいて、テーマ生成、法令分析、シミュレーション、執筆、レビューまでの一連のプロセスを自動化します。

## 特徴

- **テーマ生成**: 背景データから複数のガイドラインテーマを自動生成・改善
- **法令分析**: e-Gov法令APIを使用した関連法令の自動検索・分析
- **先行事例分析**: Tavily APIによる国際的な先行事例の検索
- **シミュレーション分析**: RIA、ステークホルダー分析、ケーススタディの並列実行
- **自動執筆**: LaTeX形式でのガイドライン章の自動執筆
- **多層レビュー**: 法令権限チェック、平易性チェック、パブリックコメント生成
- **並列実行**: LangGraphの機能を活用した効率的な並列処理

## 必要な環境

### 必須ソフトウェア

- Python 3.9以上
- pdflatex (TeX Live推奨)
- chktex (LaTeX文法チェック用)

### LaTeX環境のインストール

#### Ubuntu/Debian
```bash
sudo apt-get update
sudo apt-get install texlive-full chktex
```

#### macOS
```bash
brew install --cask mactex
brew install chktex
```

## インストール

1. リポジトリのクローン:
```bash
cd /root/guildline_pipeline
```

2. 依存パッケージのインストール:
```bash
pip install -r requirements.txt
```

3. 環境変数の設定:
```bash
cp .env.example .env
# .envファイルを編集してAPIキーを設定
```

必要なAPIキー:
- \`OPENAI_API_KEY\`: OpenAI API キー (https://platform.openai.com/api-keys)
- \`TAVILY_API_KEY\`: Tavily API キー (https://tavily.com/)

## 使用方法

### 1. 背景データの準備

\`background_data/\`ディレクトリにJSON形式で背景データを配置します:

```json
{
  "title": "ガイドラインのテーマタイトル",
  "content": "背景となる事件や動向の詳細説明..."
}
```

サンプル: \`background_data/dmm_bitcoin_incident.json\`

### 2. パイプラインの実行

基本的な実行:
```bash
python main.py
```

オプション付き実行:
```bash
python main.py --background ./background_data --model gpt-4o --num-ideas 3
```

#### コマンドラインオプション

- \`--background\`: 背景データディレクトリのパス (デフォルト: \`./background_data\`)
- \`--model\`: 使用するLLMモデル (デフォルト: \`gpt-4o\`)
- \`--num-ideas\`: 生成するテーマアイデア数 (デフォルト: \`3\`)


### 3. 出力の確認

パイプラインが成功すると、以下のファイルが生成されます:

- \`background_data/themes.json\`: 生成されたテーマ一覧
- \`background_data/output/guideline.pdf\`: 初回生成PDF
- \`background_data/output/guideline_improved.pdf\`: レビュー後の最終PDF
- \`background_data/references/guideline_example.pdf\`: 参考ガイドライン

## パイプラインの構成

### フェーズ1: 初期設定
1. 背景データの読み込み
2. LaTeX依存関係チェック
3. 環境の検証

### フェーズ2: テーマ生成
1. 背景データに基づくテーマ生成（num_ideas個）
2. テーマの改善
3. themes.jsonへの保存
4. テーマ選択

### フェーズ3: 法令・先行事例分析（並列実行）
1. 法令検索キーワード生成 → 法令API検索 → 関連性分析
2. 先行事例検索クエリ生成 → Tavily API検索

### フェーズ4: シミュレーション分析（並列実行）
1. **RIA（規制影響分析）**: 対象金融機関、コスト、システム改修、組織影響、市場競争
2. **ステークホルダー別影響分析**: 大手金融機関、地域金融機関、FinTech企業、消費者・投資家
3. **ケーススタディ分析**: 10件の取引事例生成→シミュレーション→エッジケース特定
4. **統合判定**: 総合的な実施可能性判定

### フェーズ5: ガイドライン執筆
1. 参考ガイドラインのダウンロード
2. 章構成の生成
3. 各章の執筆（LaTeX形式、「～である」調）
4. 章のレビュー（注釈必要箇所の特定）
5. 文献検索（Tavily API）
6. 章の修正（フッター注釈追加）
7. LaTeX文法チェック（chktex）
8. PDF生成（pdflatex）

### フェーズ6: レビュー（並列実行）
1. **法令権限チェック**: 各章の法令権限範囲確認・修正
2. **平易性・明確性チェック**: 専門用語の適切性、曖昧な表現の修正
3. **パブリックコメント生成**: メガバンク、地銀・信金、外資系、FinTech協会、消費者団体、学識経験者
4. **コメント対応**: 各コメントへの対応決定（修正/原案維持）・適用
5. **最終チェック・PDF生成**: guideline_improved.pdfの生成

## プロジェクト構造

```
guildline_pipeline/
├── main.py                 # エントリーポイント
├── state.py                # LangGraph状態定義
├── graph.py                # パイプライングラフ定義
├── prompts.py              # プロンプト定義
├── requirements.txt        # 依存パッケージ
├── .env.example            # 環境変数サンプル
├── README.md               # このファイル
├── nodes/                  # ノード実装
│   ├── setup_nodes.py      # 初期設定ノード
│   ├── theme_nodes.py      # テーマ生成ノード
│   ├── analysis_nodes.py   # 法令・先行事例分析ノード
│   ├── simulation_nodes.py # シミュレーション分析ノード
│   ├── writing_nodes.py    # 執筆ノード
│   └── review_nodes.py     # レビューノード
├── utils/                  # ユーティリティ
│   ├── law_api.py          # 法令API Version 2クライアント
│   ├── tavily_client.py    # Tavily APIクライアント
│   └── latex_utils.py      # LaTeX処理ユーティリティ
└── background_data/        # 背景データディレクトリ
    ├── *.json              # 背景データファイル
    ├── themes.json         # 生成されたテーマ（自動生成）
    ├── output/             # 出力PDF（自動生成）
    └── references/         # 参考資料（自動ダウンロード）
```

## 設計上の特徴

### 並列実行の活用
LangGraphの機能を使用して、以下の処理を並列実行:
- 法令検索と先行事例検索
- RIA、ステークホルダー分析、ケーススタディ
- 法令権限チェック、平易性チェック、パブリックコメント生成

### プロンプト設計
- 章執筆ベースプロンプトにより、全章で統一されたLaTeX形式と「～である」調を実現
- 金融庁の知識を活用した実用的なプロンプト設計
- 各分析フェーズで具体的な観点を明示

### エラー処理
- 各ノードでの詳細なエラーハンドリング
- ログとエラーの自動マージ（Annotated型使用）
- シミュレーション分析での策定可能性判定による早期終了

## 注意事項

1. **実行コスト**: このパイプラインはLLMを多数回呼び出すため、OpenAI APIの利用料金が発生します
2. **実行時間**: 完全なパイプライン実行には15-30分程度かかる場合があります
3. **法令API**: e-Gov法令APIには利用規約があります。大量アクセスは避けてください
4. **本番利用**: 生成されたガイドラインは必ず人間による確認・修正が必要です

## 参考資料

- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/)
- [e-Gov法令API](https://elaws.e-gov.go.jp/apitop/)
- [金融庁ウェブサイト](https://www.fsa.go.jp/)

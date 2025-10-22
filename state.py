"""
金融庁ガイドライン生成パイプライン - State定義

このモジュールは、LangGraphで使用する状態スキーマを定義します。
"""

from typing import TypedDict, List, Dict, Any, Optional, Literal, Annotated
from dataclasses import dataclass
from operator import add


class BackgroundData(TypedDict):
    """背景データの型定義"""
    title: str
    content: str


class GuidelineTheme(TypedDict):
    """ガイドラインテーマの型定義"""
    theme_id: str
    title: str
    background_data: BackgroundData
    refined_theme: str
    is_feasible: bool  # シミュレーション分析の結果、策定可能かどうか
    concerns: List[str]  # 留意点のリスト


class LawReference(TypedDict):
    """法令参照情報"""
    law_id: str
    law_title: str
    law_num: str
    content: str
    relevance: str


class PrecedentCase(TypedDict):
    """先行事例情報"""
    title: str
    url: str
    summary: str
    relevance: str


class RIAResult(TypedDict):
    """RIA（規制影響分析）結果"""
    target_institutions: str  # 対象金融機関数と規模
    compliance_cost: str  # コンプライアンスコスト推計
    system_modification: str  # システム改修必要性
    organizational_impact: str  # 人材・組織への影響
    market_competition: str  # 市場競争への影響
    is_feasible: bool  # 策定可能かどうか
    concerns: List[str]  # 留意点


class StakeholderImpact(TypedDict):
    """ステークホルダー別影響分析結果"""
    major_banks: str  # 大手金融機関への影響
    regional_banks: str  # 地域金融機関への影響
    fintech: str  # FinTech企業への影響
    consumers: str  # 消費者・投資家への影響
    is_feasible: bool
    concerns: List[str]


class CaseStudyResult(TypedDict):
    """ケーススタディ分析結果"""
    case_examples: List[str]  # 生成された取引事例
    edge_cases: List[str]  # 特定されたエッジケース
    is_feasible: bool
    concerns: List[str]


class SimulationAnalysis(TypedDict):
    """シミュレーション分析の統合結果"""
    ria: RIAResult
    stakeholder: StakeholderImpact
    case_study: CaseStudyResult
    overall_feasibility: bool
    all_concerns: List[str]


class Chapter(TypedDict):
    """章の情報"""
    chapter_num: int
    title: str
    content: str  # LaTeX形式
    review_notes: List[str]  # レビュー結果
    references: List[str]  # 参照文献


class ReviewResult(TypedDict):
    """レビュー結果"""
    law_check_issues: List[str]  # 法令権限範囲の問題
    clarity_issues: List[str]  # 平易性・明確性の問題
    public_comments: List[Dict[str, Any]]  # パブリックコメント
    modifications: List[Dict[str, str]]  # 修正内容


class PipelineState(TypedDict, total=False):
    """パイプライン全体の状態を管理する型定義

    total=Falseにより、一時的なフィールド（_で始まるもの）をオプショナルにする
    """

    # 初期設定（必須）
    model_name: str
    num_ideas: int
    background_dir: str
    latex_available: bool

    # 背景データとテーマ
    background_data: List[BackgroundData]
    themes: List[GuidelineTheme]
    selected_theme: Optional[GuidelineTheme]

    # リファインループ管理
    refine_iteration: int  # 現在のリファイン反復回数
    max_refine_iterations: int  # 最大リファイン反復回数（デフォルト: 3）
    refine_history: List[Dict[str, Any]]  # リファイン履歴（理由と改善内容）- 並列実行対応のため通常のListに変更

    # 法令・先行事例分析（Phase 3の新しいキー）
    law_keywords: List[str]  # 法令検索キーワード
    laws: List[Dict[str, Any]]  # 取得した法令データ
    law_authority_check: Optional[Dict[str, Any]]  # 法令権限チェック結果
    precedent_queries: List[str]  # 先行事例検索クエリ
    precedents: List[Dict[str, Any]]  # 取得した先行事例
    relevant_precedents: List[Dict[str, Any]]  # 関連性のある先行事例

    # 旧Phase 3のキー（後方互換性のため保持）
    law_references: Annotated[List[LawReference], add]
    precedent_cases: Annotated[List[PrecedentCase], add]

    # 一時的な分析データ（内部使用のみ）
    _law_keywords: List[str]
    _raw_laws: List[Dict[str, str]]
    _precedent_queries: List[str]
    _ria_result: RIAResult
    _stakeholder_result: StakeholderImpact
    _case_examples: List[Dict[str, Any]]
    _case_study_result: CaseStudyResult
    _law_check_issues: List[str]
    _clarity_check_issues: List[str]
    _chapters_with_law_issues: List[Chapter]  # 並列チェック用の一時保存
    _chapters_with_clarity_issues: List[Chapter]  # 並列チェック用の一時保存
    _public_comments: List[Dict[str, Any]]
    _comment_responses: List[Dict[str, Any]]
    _modifications_needed: List[Dict[str, str]]

    # シミュレーション分析
    simulation_analysis: Optional[SimulationAnalysis]

    # ガイドライン執筆
    chapter_structure: List[str]  # 章構成のリスト
    chapters: List[Chapter]  # 執筆された章
    guideline_example_path: Optional[str]  # ダウンロードした例示ガイドライン

    # レビュー
    review_result: Optional[ReviewResult]

    # 最終成果物
    final_pdf_path: Optional[str]

    # エラーとログ（並列実行時に自動マージ）
    errors: Annotated[List[str], add]
    logs: Annotated[List[str], add]


def create_initial_state(
    model_name: str = "gpt-4o-mini",
    num_ideas: int = 3,
    background_dir: str = "./background_data",
    max_refine_iterations: int = 5
) -> PipelineState:
    """初期状態を作成する"""
    return PipelineState(
        model_name=model_name,
        num_ideas=num_ideas,
        background_dir=background_dir,
        latex_available=False,
        background_data=[],
        themes=[],
        selected_theme=None,
        # リファインループ管理
        refine_iteration=0,
        max_refine_iterations=max_refine_iterations,
        refine_history=[],
        # Phase 3の新しいキー
        law_keywords=[],
        laws=[],
        law_authority_check=None,
        precedent_queries=[],
        precedents=[],
        relevant_precedents=[],
        # 旧Phase 3のキー
        law_references=[],
        precedent_cases=[],
        simulation_analysis=None,
        chapter_structure=[],
        chapters=[],
        guideline_example_path=None,
        review_result=None,
        final_pdf_path=None,
        errors=[],
        logs=[]
    )

"""
法令API Version 2 クライアント

e-Gov法令APIを使用して、法令の検索と本文取得を行います。
"""

import requests
import json
import time
from typing import List, Optional, Dict, Any


class LawAPIClient:
    """法令API Version 2 のクライアントクラス"""

    BASE_URL = "https://laws.e-gov.go.jp/api/2"

    def __init__(self):
        self.session = requests.Session()

    def search_laws(
        self,
        keyword: str,
        limit: int = 5,
        repeal_status: str = "None"
    ) -> List[Dict[str, Any]]:
        """
        法令名で法令を検索する

        Args:
            keyword: 検索キーワード（法令名の部分一致）
            limit: 取得する最大件数
            repeal_status: 廃止状態（"None"で現行法令のみ）

        Returns:
            法令情報のリスト
        """
        url = f"{self.BASE_URL}/laws"
        params = {
            "law_title": keyword,
            "repeal_status": repeal_status,
            "page": 1,
            "limit": limit
        }

        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            laws = data.get('laws', [])
            return laws

        except requests.exceptions.RequestException as e:
            print(f"法令検索エラー（キーワード: {keyword}）: {e}")
            return []
        except json.JSONDecodeError:
            print(f"法令検索レスポンスのJSONパースエラー（キーワード: {keyword}）")
            return []

    def get_law_text(self, law_id: str) -> Optional[Dict[str, Any]]:
        """
        法令IDから法令本文を取得する

        Args:
            law_id: 法令ID

        Returns:
            法令本文のJSON構造、エラー時はNone
        """
        url = f"{self.BASE_URL}/law_data/{law_id}"
        params = {
            "response_format": "json"
        }

        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            return data.get('law_full_text')

        except requests.exceptions.RequestException as e:
            print(f"法令本文取得エラー（ID: {law_id}）: {e}")
            return None
        except json.JSONDecodeError:
            print(f"法令本文レスポンスのJSONパースエラー（ID: {law_id}）")
            return None

    def parse_text_from_json(self, element: Any) -> str:
        """
        法令本文のJSON構造を再帰的にたどり、テキストを抽出する

        Args:
            element: JSON要素

        Returns:
            抽出されたテキスト
        """
        if isinstance(element, str):
            return element

        if isinstance(element, dict) and 'children' in element:
            full_text = []
            for child in element.get('children', []):
                full_text.append(self.parse_text_from_json(child))

            tag = element.get('tag')
            if tag in ["Paragraph", "ArticleTitle", "ArticleCaption", "LawTitle"]:
                return "\n" + "".join(full_text).strip() + "\n"

            return "".join(full_text)

        return ""

    def search_and_get_full_text(
        self,
        keyword: str,
        limit: int = 3
    ) -> List[Dict[str, str]]:
        """
        キーワードで法令を検索し、本文も取得する

        Args:
            keyword: 検索キーワード
            limit: 取得する最大件数

        Returns:
            法令情報と本文のリスト
            各要素: {"law_id": str, "law_title": str, "law_num": str, "content": str}
        """
        results = []
        laws = self.search_laws(keyword, limit=limit)

        for law in laws:
            law_info = law.get('law_info', {})
            revision_info = law.get('revision_info', {})

            law_id = law_info.get('law_id', '')
            law_title = revision_info.get('law_title', '')
            law_num = law_info.get('law_num', '')

            if not law_id:
                continue

            # API負荷軽減のため少し待機
            time.sleep(0.3)

            law_text_json = self.get_law_text(law_id)
            if law_text_json:
                full_text = self.parse_text_from_json(law_text_json)
                cleaned_text = "\n".join(
                    line.strip() for line in full_text.splitlines() if line.strip()
                )

                results.append({
                    "law_id": law_id,
                    "law_title": law_title,
                    "law_num": law_num,
                    "content": cleaned_text
                })

        return results

    def batch_search_laws(
        self,
        keywords: List[str],
        limit_per_keyword: int = 2
    ) -> List[Dict[str, str]]:
        """
        複数のキーワードで法令を一括検索し、本文も取得する

        各キーワードについて:
        1. 法令一覧検索（法令名の部分一致、現行法令のみ）
        2. 各法令IDから法令本文を取得（JSON形式）
        3. JSON構造を再帰的にパースしてテキスト抽出
        4. 重複除去（同じ法令IDは1回のみ）

        Args:
            keywords: 検索キーワードのリスト
            limit_per_keyword: キーワードごとの取得件数（デフォルト: 2件）

        Returns:
            法令情報と本文のリスト（重複除去済み）
            各要素の形式:
            {
                "law_id": str,        # 法令ID
                "law_title": str,     # 法令名
                "law_num": str,       # 法令番号
                "content": str        # 法令本文（整形済みテキスト）
            }
        """
        all_results = []
        seen_law_ids = set()

        for keyword in keywords:
            print(f"法令検索中: {keyword}")

            # 1. 法令一覧の取得
            laws = self.search_laws(keyword, limit=limit_per_keyword)

            for law in laws:
                law_info = law.get('law_info', {})
                revision_info = law.get('revision_info', {})

                law_id = law_info.get('law_id', '')
                law_title = revision_info.get('law_title', 'N/A')
                law_num = law_info.get('law_num', 'N/A')

                # 重複チェック
                if not law_id or law_id in seen_law_ids:
                    continue

                # 2. 法令本文の取得
                # APIへの連続アクセス負荷軽減のため、少し待機
                time.sleep(0.5)

                law_full_text_json = self.get_law_text(law_id)

                if law_full_text_json:
                    # 3. 本文JSONのパース
                    full_text = self.parse_text_from_json(law_full_text_json)

                    # 読みやすさのために先頭・末尾の空白と連続改行を整理
                    cleaned_text = "\n".join(
                        line.strip() for line in full_text.splitlines() if line.strip()
                    )

                    # 結果を追加
                    all_results.append({
                        "law_id": law_id,
                        "law_title": law_title,
                        "law_num": law_num,
                        "content": cleaned_text
                    })

                    seen_law_ids.add(law_id)
                    print(f"  ✓ 取得完了: {law_title} ({law_num})")
                else:
                    print(f"  ✗ 本文取得失敗: {law_title} ({law_num})")

            # 次のキーワードまで少し待機（API負荷軽減）
            time.sleep(0.3)

        print(f"\n合計 {len(all_results)} 件の法令本文を取得しました（重複除去済み）")
        return all_results

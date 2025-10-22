"""
Tavily API クライアント

Tavily APIを使用して、先行事例や文献情報を検索します。
"""

import os
from typing import List, Dict, Any, Optional
from tavily import TavilyClient


class TavilySearchClient:
    """Tavily APIのクライアントクラス"""

    def __init__(self, api_key: Optional[str] = None):
        """
        Args:
            api_key: Tavily APIキー（省略時は環境変数TAVILY_API_KEYを使用）
        """
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        if not self.api_key:
            raise ValueError("Tavily APIキーが設定されていません")
        self.client = TavilyClient(api_key=self.api_key)

    def search(
        self,
        query: str,
        max_results: int = 5,
        search_depth: str = "advanced"
    ) -> List[Dict[str, Any]]:
        """
        クエリで検索を実行する

        Args:
            query: 検索クエリ
            max_results: 取得する最大件数
            search_depth: 検索の深さ（"basic" or "advanced"）

        Returns:
            検索結果のリスト
            各要素: {"title": str, "url": str, "content": str, "score": float}
        """
        try:
            response = self.client.search(
                query=query,
                max_results=max_results,
                search_depth=search_depth
            )

            results = response.get('results', [])
            return results

        except Exception as e:
            print(f"Tavily検索エラー（クエリ: {query}）: {e}")
            return []

    def batch_search(
        self,
        queries: List[str],
        max_results_per_query: int = 3
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        複数のクエリで一括検索する

        Args:
            queries: 検索クエリのリスト
            max_results_per_query: クエリごとの取得件数

        Returns:
            クエリごとの検索結果の辞書
        """
        all_results = {}

        for query in queries:
            print(f"検索中: {query}")
            results = self.search(query, max_results=max_results_per_query)
            all_results[query] = results

        return all_results

    def search_for_references(
        self,
        queries: List[str],
        max_results: int = 3
    ) -> List[Dict[str, str]]:
        """
        文献情報を検索し、参照情報として整形する

        Args:
            queries: 検索クエリのリスト
            max_results: 取得する最大件数

        Returns:
            参照情報のリスト
            各要素: {"title": str, "url": str, "summary": str}
        """
        references = []
        seen_urls = set()

        for query in queries:
            results = self.search(query, max_results=max_results)

            for result in results:
                url = result.get('url', '')
                if url and url not in seen_urls:
                    references.append({
                        "title": result.get('title', ''),
                        "url": url,
                        "summary": result.get('content', '')[:500]  # 最初の500文字
                    })
                    seen_urls.add(url)

        return references

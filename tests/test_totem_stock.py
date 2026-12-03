import unittest
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, patch

from totemStock import handlers, kb_quotes, stock_codes
from totemStock.broker import StockQuote


class TotemStockTest(unittest.TestCase):
    def test_fx_lists_kb_currency_pairs_in_their_returned_units(self):
        body = {"out2": [
            {"crncy_cd": "USDKRWSMBS", "cls_prc_p4": "       1321.6000"},
            {"crncy_cd": "JPYKRWCOMP", "cls_prc_p4": "          8.2090"},
            {"crncy_cd": "EURUSDCOMP", "cls_prc_p4": "          1.0824"},
        ]}
        update = {"message": {"chat": {"id": 123}, "text": "/fx@testbot"}}
        with (
            patch("totemStock.kb_quotes.request_quote_body", return_value=body) as rates,
            patch("lib.telegram.send_text") as send,
        ):
            handlers.handle_update(update, "token", 123, "testbot", broker=kb_quotes)
            rates.assert_called_once_with(kb_quotes.EXCHANGE_RATE_URL, {}, "환율")
            reply = send.call_args.args[2]
            self.assertIn("환율 3개 통화쌍", reply)
            self.assertIn("USD/KRW  1,321.6000", reply)
            self.assertIn("JPY/KRW  8.2090", reply)
            self.assertIn("EUR/USD  1.0824", reply)
            self.assertIn("출처: KB증권", reply)

    def test_stock_menu_renders_ranked_buttons_and_click_uses_the_stock_code(self):
        records = [{"is_cd": f"{rank:06d}", "is_nm": f"테스트 종목 {rank}"} for rank in range(1, 13)]
        menu = {"message": {"chat": {"id": 123}, "text": "/stock@testbot"}}
        click = {"callback_query": {"id": "click", "message": {"chat": {"id": 123}}, "data": "stock:000003"}}
        with (
            patch("totemStock.kb_quotes.request_quote_body", return_value={"out": records}) as ranking,
            patch("totemStock.kb_quotes.get_stock_quote", return_value=StockQuote("테스트 종목 3", 1000, "KRX·NXT 통합", "KB증권")) as quote,
            patch("lib.telegram.send_text") as send,
            patch("lib.telegram.answer_callback_query") as answer,
        ):
            handlers.handle_update(menu, "token", 123, "testbot", broker=kb_quotes)
            ranking.assert_called_once_with(
                kb_quotes.MARKET_CAP_RANKING_URL, {"inq_cnt": "10"}, "시가총액 순위",
            )
            self.assertIn("시가총액 상위 10개", send.call_args.args[2])
            keyboard = send.call_args.kwargs["reply_markup"]["inline_keyboard"]
            self.assertEqual([len(row) for row in keyboard], [2] * 5 + [1])
            self.assertEqual(keyboard[1][0], {"text": "3. 테스트 종목 3", "callback_data": "stock:000003"})
            self.assertEqual(keyboard[-1][0]["callback_data"], "stock:input")
            quote.assert_not_called()

            handlers.handle_update(click, "token", 456, "testbot", broker=kb_quotes)
            quote.assert_not_called()
            answer.assert_not_called()
            handlers.handle_update(click, "token", 123, "testbot", broker=kb_quotes)
            answer.assert_called_once_with("token", "click")
            quote.assert_called_once_with("000003")
            self.assertIn("현재가: 1,000원", send.call_args.args[2])

    def test_stock_input_button_only_looks_up_replies_to_its_prompt(self):
        chat = {"id": 123}
        prompt = {
            "from": {"is_bot": True, "username": "testbot"},
            "text": f"{handlers.STOCK_INPUT_PROMPT}\n입력 요청한 팀원",
        }
        click = {"callback_query": {"id": "click", "from": {"id": 456}, "message": {"chat": chat}, "data": "stock:input"}}
        with (
            patch("lib.telegram.send_text") as send,
            patch("lib.telegram.answer_callback_query") as answer,
            patch("totemStock.handlers.resolve_stock_code", return_value="068270") as resolve,
            patch("totemStock.kb_quotes.get_stock_quote", return_value=StockQuote("셀트리온", 1000, "KRX·NXT 통합", "KB증권")) as quote,
        ):
            handlers.handle_update(click, "token", 123, "testbot", broker=kb_quotes)
            answer.assert_called_once_with("token", "click")
            self.assertTrue(send.call_args.kwargs["reply_markup"]["force_reply"])
            self.assertIn("tg://user?id=456", send.call_args.args[2])
            quote.assert_not_called()

            for previous in ({}, {**prompt, "text": "다른 봇 메시지"}, {**prompt, "from": {"is_bot": False, "username": "someone"}}):
                update = {"message": {"chat": chat, "text": "셀트리온", "reply_to_message": previous}}
                handlers.handle_update(update, "token", 123, "testbot", broker=kb_quotes)
            resolve.assert_not_called()

            for query in ("셀트리온", "068270"):
                update = {"message": {"chat": chat, "text": query, "reply_to_message": prompt}}
                handlers.handle_update(update, "token", 123, "testbot", broker=kb_quotes)
                resolve.assert_called_with(query)
                quote.assert_called_with("068270")
                self.assertIn("셀트리온 (068270)", send.call_args.args[2])

    def test_index_commands_use_kb_chart_and_take_the_latest_trading_date(self):
        response = Mock()
        response.json.return_value = {
            "dataHeader": {"resultCode": "200", "processCode": "0024"},
            "dataBody": {"out2": [
                {"dt": "20261202", "cls_prc_p2": "1000.00"},
                {"dt": "20261203", "cls_prc_p2": "987.50", "bdy_cmpr": "", "bdy_cls_prc_p2": "1,000.00"},
            ]},
        }
        with (
            patch("totemStock.kb_auth.get_access_token", return_value="test-token"),
            patch("totemStock.kb_quotes.env.get_required_env", return_value="test-key"),
            patch("totemStock.kb_quotes.requests.post", return_value=response) as post,
            patch("lib.telegram.send_text") as send,
        ):
            for command, market, index_id in (("kospi", "5", "KGG01P"), ("kosdaq", "6", "QGG01P")):
                with self.subTest(command=command):
                    update = {"message": {"chat": {"id": 123}, "text": f"/{command}@testbot"}}
                    handlers.handle_update(update, "token", 123, "testbot", broker=kb_quotes)
                    self.assertEqual(post.call_args.args[0], kb_quotes.CHART_URL)
                    body = post.call_args.kwargs["json"]["dataBody"]
                    self.assertEqual((body["mkt_clsf"], body["is_cd"], body["chrt_clsf"]), (market, index_id, "D"))
                    reply = send.call_args.args[2]
                    self.assertIn(f"{command.upper()} 종합지수", reply)
                    self.assertIn("최근 일봉 지수: 987.50p", reply)
                    self.assertIn("전일 대비: -12.50p (-1.25%)", reply)
                    self.assertIn("기준 거래일: 2026-12-03", reply)

    def test_missing_preferred_stock_uses_master_after_date_fallback(self):
        response = Mock()
        response.json.return_value = {
            "response": {
                "header": {"resultCode": "00"},
                "body": {"totalCount": 0, "items": ""},
            },
        }
        with (
            patch("totemStock.stock_codes.env.get_required_env", return_value="test-key"),
            patch("totemStock.stock_codes.datetime") as clock,
            patch("totemStock.stock_codes.requests.get", return_value=response) as get,
            patch("totemStock.stock_codes.load_master_codes", side_effect=[{"삼성전자우": {"005935"}}, {}]),
        ):
            clock.now.return_value = datetime(2026, 12, 3)
            self.assertEqual(stock_codes.resolve_stock_code("삼성전자우"), "005935")
        params = [call.kwargs["params"] for call in get.call_args_list]
        self.assertEqual([item["basDt"] for item in params], [
            "20261202", "20261201", "20261130", "20261129", "20261128", "20261127", "20261126",
        ])
        self.assertTrue(all(item["itmsNm"] == "삼성전자우" for item in params))

    def test_kb_integrated_quote_accepts_its_live_success_code(self):
        response = Mock()
        response.json.return_value = {
            "dataHeader": {"resultCode": "200", "processCode": "0024"},
            "dataBody": {
                "is_nm": "삼성전자우 ", "now_prc": "0000081234",
                "bdy_cmpr_ccd": "5", "bdy_cmpr": "500", "up_dwn_r_p2": "    0.61",
                "opn_prc_tl_amt": "1319901", "acml_vlm": "2436023",
            },
        }
        with (
            patch("totemStock.kb_auth.get_access_token", return_value="test-token"),
            patch("totemStock.kb_quotes.env.get_required_env", return_value="test-key"),
            patch("totemStock.kb_quotes.requests.post", return_value=response) as post,
        ):
            quote = kb_quotes.get_stock_quote("005935")
        payload = post.call_args.kwargs["json"]
        self.assertTrue(payload["dataHeader"]["ipAddr"])
        self.assertEqual(payload["dataBody"], {"excg_clsf": "0", "shrt_cd": "005935"})
        self.assertEqual((quote.name, quote.price), ("삼성전자우", 81_234))
        self.assertEqual((quote.market, quote.source), ("KRX·NXT 통합", "KB증권"))
        self.assertEqual((quote.change_amount, quote.change_rate), (-500, Decimal("-0.61")))
        self.assertEqual(quote.market_cap_won, 131_990_100_000_000)
        self.assertEqual(quote.volume, 2_436_023)

#!/usr/bin/env python3
"""
ISO 9001 News — 自动部署流水线
===============================
1. 运行 Web 采集 → 获取最新 ISO 9001 新闻
2. 合并手动维护数据 + 网络采集数据
3. 生成 index.html
4. Git commit + push 到 GitHub Pages
5. 验证部署状态

用法：
  python deploy.py           # 完整流水线
  python deploy.py --dry-run # 只生成不推送
  python deploy.py --no-push # 生成+commit，不push
"""

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta

# ============================
# 配置
# ============================
REPO_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_FILE = os.path.join(REPO_DIR, "index_template.html")
OUTPUT_FILE = os.path.join(REPO_DIR, "index.html")
GH_USER = "tanjinrong21-ux"
GH_REPO = "iso9001-news"
PAGES_URL = f"https://{GH_USER}.github.io/{GH_REPO}/"

# 已知新闻源（手动维护，作为基础数据）
MANUAL_SOURCES = [
    {
        "source": "DAkkS（德国认可机构）",
        "url": "https://www.dakks.de/en/news/dakks-transition-plan-for-din-en-iso-9001-2026.html",
        "title": "德国 DAkkS 明确 ISO 9001:2026 认可转换路径 — 以文件评审为主，即日起受理转换申请",
        "summary": "德国认可机构 DAkkS 于 2026-11-25 发布技术通告，公布针对 DIN EN ISO 9001:2026 的认可转换安排：已获 DAkkS 认可的合格评定机构（CAB）须提交「扩大认可范围」的变更申请，并附差距分析与证明已实施修订要求的清晰证据；DAkkS 以提交文件为基础进行转换评审（document review），通常无需现场评审，评审中如有疑问可要求补充证据或文件；评审由已按 DIN EN ISO 9001:2026 培训的 DAkkS 评审员执行。转换申请现已可提交，已提交的正在处理；CAB 须在 2029-09-30 前完成其客户的证书转换。实务含义：德国路径的转换成本主要落在文件（差距分析+实施证据）而非现场人日；对德资或在德认证客户，选择已获 DAkkS 转换决定的认证机构可缩短新版证书的等待时间；同时仍受「认证机构自身认可转换完成前不得签发新版认可证书」这一普遍约束。",
        "date": "2026-11-25",
        "tags": ["official", "transition"]
    },
    {
        "source": "Inmetro/Cgcre（巴西认可机构）",
        "url": "https://www.gov.br/inmetro/pt-br/assuntos/acreditacao-reconhecimento-bpl/comunicados/dicor-alerta/2026/oficio-circular-18-orientacao-para-transicao-da-norma-iso-9001-2026.pdf",
        "title": "巴西 Inmetro 第 18/2026 号通函 — 认证机构须在 2027-06-30 前于 Orquestra 系统提交转换声明",
        "summary": "巴西国家计量、质量与技术研究院（Inmetro）认可协调处（Cgcre/Dicor）于 2026-10-27 发布第 18/2026 号通函，面向获 Cgcre 认可的质量管理体系认证机构给出 ISO 9001:2026 转换指引：认证机构须遵循 Global ACI-TECH-3-TR 2029-09-30 (M) 第 5.2 条「合格评定机构行动与流程」，并按该文件附录 A 模板提交转换声明及支撑证据；须在 2027-06-30 前通过 Orquestra 系统启动适格（Adequação）流程并上传声明与证据；Cgcre/Dicor 完成文件分析后于 2027-09-30 前作出决定，只有证实转换行动全部落实才给出有利决定并换发认可证书。转换完成后，Cgcre 将以 ISO 9001:2026 为基础开展办公室评审与见证评审：办公室评审核查转换条款的实施情况（含获证客户的转换进度）；认证机构在新版下的首次认证审核须通报 Cgcre，以判断是否需安排见证，确保在 2029-09-30 转换期结束前至少完成一次新版见证评审。不打算转换的机构须主动告知。实务含义：巴西路径把「客户转换进度」纳入对认证机构的监督，出口巴西或与巴西供应商互认时，可要求对方出示其在 Orquestra 中的转换状态。",
        "date": "2026-10-27",
        "tags": ["official", "transition"]
    },
    {
        "source": "BASEC（英国认证机构）",
        "url": "https://www.basec.org.uk/news/2026/11/4/iso-90012026-iso-140012026-transition-update/",
        "title": "英国 BASEC 过渡方案：2027 年起监督审核内嵌差距分析，客户不额外增加审核工时",
        "summary": "英国 UKAS 认可认证机构 BASEC 于 2026-11-04 发布 ISO 9001:2026 与 ISO 14001:2026 过渡更新：客户须在 2029-09-30 前完成 ISO 9001 转换（ISO 14001 为 2029-04-14）。为不增加客户成本，自 2027 年起 BASEC 所有 ISO 9001/14001 客户的监督审核中均内嵌差距分析（gap analysis）内容，客户可在监督审核周期内自行选择何时进行，从而无需另行安排额外监督审核时间即可完成转换；所有现行证书须在截止日前按 2026 版换发。BASEC 同时说明，全体管理体系审核员正在接受新版标准培训，其自身管理体系文件也在同步更新，以便 2027 年接受 UKAS 的认可转换评审。实务含义：把转换嵌入既有审核周期、由认证机构承担差距分析工作，是「零额外审核工时」路径的一种做法；企业在与认证机构商谈过渡安排时，可就「差距分析是否并入监督审核、是否另计人日」明确写入合同条款。",
        "date": "2026-11-04",
        "tags": ["transition", "analysis"]
    },
    {
        "source": "DIN（德国标准化学会）/ DIN Media",
        "url": "https://www.din.de/de/din-und-seine-partner/presse/mitteilungen/iso-9001-neue-ausgabe-1290976",
        "title": "德国 DIN 发布 DIN EN ISO 9001:2026-11 — 德英双语正式版可订购，取代 2015 版及 2024 修正案",
        "summary": "DIN 于 2026-10-09 发布新闻并上架 DIN EN ISO 9001:2026-11《质量管理体系 — 要求》（德文与英文对照，104 页），等同采用 EN ISO 9001:2026，取代 DIN EN ISO 9001:2015-11 及 DIN EN ISO 9001/A1:2024-11，其中国际版 ISO 9001:2026-09 已于 2026-09-16 发布。该版本自 2026-10-08 起可在 DIN Media 订购，是德国及欧洲认证与审核所依据的正式文本。DIN 说明本次修订在范围、标题与基本结构上保持不变，重点在于：强化领导作用并把质量文化与道德行为写入要求；更清晰区分风险与机遇，要求组织在防范风险的同时主动识别并利用机会；把质量管理与组织情境及战略方向更紧密关联；采用现行协调结构，便于与 ISO 14001、ISO 45001 等体系整合。DIN 首席运营官 Matthias Patz 表示「质量是领导任务，不能简单交给质量部门」。已获 2015 版认证的组织无需重建体系，但须在 2029 年 9 月前完成转换，并建议利用过渡期复核流程、职责与决策路径。对在华德资企业、以及以 DIN/EN 文本作为审核依据的项目，此版本可作为条款对标依据。",
        "date": "2026-10-09",
        "tags": ["official", "revision"]
    },
    {
        "source": "UKAS（英国认可机构）",
        "url": "https://www.ukas.com/resources/technical-bulletins/qms-iso-9001-2026-transition",
        "title": "UKAS 发布过渡通告修订版 1 — 11 月 1 日起启动 ISO 9001:2026 认可转换评审",
        "summary": "英国认可机构 UKAS 于 2026-10-07 发布《QMS ISO 9001:2026 过渡》技术通告修订版 1，取代 9 月 16 日原版，改为分两批作出认可转换决定：自 2026-11-01 起 UKAS 具备开展转换评审活动的能力；2027-01-31 前完成首批转换决定；自 2027-02-01 起按认证机构（CAB）准备程度分批推进，全部转换决定须在 2027-09-30 前完成。转换评审以 CAB 自声明加实施证据为基础，CAB 须完成书面差距分析、识别适用变更、落实更改、确保人员具备新版评审能力，并建立客户转换安排。通告同时明确：自 2028-03-16 起 CAB 不得再受理 ISO 9001:2015 新申请，全部获证客户须在 2029-09-30 前完成转换；在 UKAS 正式批准其认可转换前，CAB 颁发的 2026 版证书不得宣称为 UKAS 认可。",
        "date": "2026-10-07",
        "tags": ["official", "transition"]
    },
    {
        "source": "ISO/TC 176/SC 2",
        "url": "https://committee.iso.org/sites/tc176sc2/home/news/content-left-area/news-and-updates/news-6.html",
        "title": "ISO/TC 176/SC 2 第 53 次全会在伦敦举行 — ISO 9002 进入 FDIS 阶段，ISO 9004 拟 2027 年启动修订",
        "summary": "ISO/TC 176/SC 2 于 2026-10-27 发布消息：第 53 次全会已于 2026-10-15 在伦敦以线下方式召开，这是 ISO 9001:2026 出版后的首次全会，会上检视在研项目进展并确定后续工作。要点：一是 SC 2 正式致谢 WG 29 专家对 ISO 9001 修订的贡献，WG 29 将再开一次会议复盘项目并总结经验；二是 ISO 9002（ISO 9001 应用指南）修订进展顺利，最终国际标准草案（FDIS）预计 2027 年初分发各成员体；三是面向小型企业的 ISO 9001 手册同步修订，以反映 2026 版变化，成员体可经国家标准化机构或联络组织提交意见；四是全会同意于 2027 年设立新的任务组（TG），为 ISO 9004 的可能修订做前期准备；五是继续开发 SC 2 绩效度量指标。对已获证组织而言，这意味着指南类文件将在 2027 年陆续更新，可作为过渡实施的配套参考。",
        "date": "2026-10-27",
        "tags": ["official", "transition"]
    },
    {
        "source": "ACCREDIA（意大利认可机构）",
        "url": "https://www.accredia.it/wp-content/uploads/2026/10/Circolare_informativa_DC_41-2026_ENG-Transition-to-ISO9001-2026-and-ISO14001-2026.pdf",
        "title": "ACCREDIA 发布第 41/2026 号通告 — ISO 9001:2026 与 ISO 14001:2026 认可转换操作安排",
        "summary": "意大利认可机构 ACCREDIA 于 2026-10-20 签发信息通告第 41/2026 号（Ref. DC2026SPM145），首次把 Global ACI 的强制性过渡要求落地为认可机构层面的操作程序，并给出 ISO 9001:2026 五道关键期限：ACCREDIA 自身具备按新版评审的能力 2027-03-31；获认可认证机构（CAB）提交过渡声明及支持文件 2027-06-30；ACCREDIA 完成 CAB 认可转换决定 2027-09-30；停止按 ISO 9001:2015 颁发新证书 2028-03-31；过渡期结束、2015 版证书失效 2029-09-30。通告同时明确：CAB 完成内部适配后即可开展新版审核，但在 ACCREDIA 经 CSA CI 决议批准其认可转换前，不得颁发新版证书；自通告签发日起可受理新版认可申请。这是首个公开的国家/地区级落地时间表，对判断各认可机构节奏具参考价值。",
        "date": "2026-10-20",
        "tags": ["official", "transition"]
    },
    {
        "source": "ISO/TC 176/SC 2",
        "url": "https://committee.iso.org/sites/tc176sc2/home/news/content-left-area/news-and-updates/news-2.html",
        "title": "ISO/TC 176/SC 2 正式发布：ISO 9001:2026 已出版 — 附五条过渡时间节点",
        "summary": "ISO/TC 176/SC 2 于 2026-09-28 由 Mark Finewood 发布公告《ISO 9001:2026 has been released!》，确认 ISO 9001:2026 已于 2026-09-16 出版，并集中列出五条过渡指引：认可机构最迟 2027-03-31 具备按新版评审能力；获认可认证机构 2027-06-30 前提交过渡声明及支持信息；认可机构过渡决定 2027-09-30 前完成；自 2028-03-31 起新的和初次认可认证只能按 ISO 9001:2026 颁发；已获 2015 版认证的组织须在 2029-09-30 前完成过渡，可在例行监督审核、再认证审核中完成，也可另做专项过渡审核。公告强调本次修订是在既有框架上的更新：措辞更清晰，更强调领导力、质量文化与责任担当，风险与机遇表述更明确，新增附录 A 澄清关键术语与条款意图，并与其他管理体系标准保持更好对齐。",
        "date": "2026-09-28",
        "tags": ["official", "transition"]
    },
    {
        "source": "SCC（加拿大标准理事会）",
        "url": "https://scc-ccn.ca/accreditation/bulletins/quality-management-systems-transition-iso-90012026",
        "title": "加拿大 SCC 第 2026-23 号公告 — ISO 9001:2026 认可过渡安排与 CAB 提交要求",
        "summary": "加拿大标准理事会（SCC）于 2026-09-25 发布第 2026-23 号公告，面向管理体系认可项目（MSAP）的获认可客户、申请人、认可咨询小组及评审员，明确 ISO 9001:2026（含 Global ACI-TECH-3-TR 2029-09-30 (M)）均于 2026-09-16 生效，属 Level 5 标准，修订直接影响合格评定机构（CAB）。CAB 须提交的证据包包括：过渡计划、为支撑新版认证项目能力而更新的 CAB 文件、审核人日变更、证书控制安排，且须自行向 SCC 证明其已充分覆盖新版要求与能力需求。关键节点：2027-03-31 起 SCC 开始过渡评审；最迟 2027-06-30 提交附录 A 过渡声明及支持文件；2027-09-30 前完成 SCC 的过渡决定（含认可文件/证书签发）；此后仅受理 2026 版申请；所有现行认证须转换为 2026 版。",
        "date": "2026-09-25",
        "tags": ["official", "transition"]
    },
    {
        "source": "ANSI",
        "url": "https://www.ansi.org/standards-news/all-news/9-16-26-first-full-revision-of-iso-9001-in-a-decade-now-available-from-ansi",
        "title": "ANSI：十年来首次全面修订 — ISO 9001:2026 已可通过 ANSI 网络书店获取",
        "summary": "美国国家标准机构 ANSI 于 2026-09-16 发文称 ISO 9001:2026 是这一全球应用最广质量管理标准十余年来首次全面修订，并概括六项更新：风险与机遇的区分更清晰，鼓励组织像防范挫折一样主动寻找改进机会；更强调质量文化、价值观与道德行为，明确领导层在营造质量环境中的角色；更重视变更管理，帮助组织有意识地而非被动应对转变；气候变化内容并入正文（吸收 2015 版 2024 修正案）；修订附录 A 阐释要求意图以降低歧义误读，对首次使用者与小微企业尤其友好；通过最新协调结构加强与其他管理体系标准对齐，使整合体系运行更高效。ANSI 总裁 Laurie E. Locascio 表示信任不是宣称出来的，而是通过开放、平衡与共识建立的。文中提示：认证机构须先由认可机构完成自身过渡，才能颁发新版证书，组织应尽早与认证机构排定过渡审核。",
        "date": "2026-09-16",
        "tags": ["official", "analysis"]
    },
    {
        "source": "Smithers",
        "url": "https://www.smithers.com/resources/2026/september/iso-9001-2026-is-here-what-your-business-must-know",
        "title": "Smithers：ISO 9001:2026 已生效 — 审核关注点与过渡实操要点",
        "summary": "Smithers 于 2026 年 9 月发布的实务解读，站在审核视角拆解新版变化：一是质量文化与道德要求升级，领导层须证明质量价值观已嵌入全业务而非局限于质量部门，质量从合规职能回归全员共担；二是风险与机遇管理更严格，简单的风险登记表已不够，组织需有分析、排序与行动计划，以改善决策并激发真正的创新机会；三是变更管理要求收紧，凡可能影响质量绩效的重大变更，都须能证明策划、沟通、监测与评审有效；四是气候变化考量直接纳入标准正文，组织须评估气候议题与其业务环境、相关方及质量目标的相关性。文章同时引用 NSF 技术方案经理 Marco Brunato 的观点：新版与 ISO 协调结构一致，同时回应组织韧性、道德行为、知识管理与气候议题等当代挑战。审核仍以有效性为核心，而非文件化程度。",
        "date": "2026-09-16",
        "tags": ["analysis", "transition"]
    },
    {
        "source": "ISO/TC 176",
        "url": "https://committee.iso.org/sites/tc176/home/news/content-left-area/news-and-updates/news.html",
        "title": "ISO/TC 176 官方公告：ISO 9001:2026 已发布 — 附完整过渡时间表",
        "summary": "ISO/TC 176 于 2026-09-23 由 Mark Finewood 发布公告确认 ISO 9001:2026 已于 2026-09-16 出版，并给出经 Global ACI 确认的过渡关键节点：认可机构最迟 2027-03-31 具备对 ISO 9001:2026 实施评审的能力；获认可的认证机构须在 2027-06-30 前提交过渡声明及支持性信息；认可机构的过渡决定须在 2027-09-30 前完成；自 2028-03-31 起，新的和初次认可认证只能依据 ISO 9001:2026 颁发；已获 ISO 9001:2015 认证的组织须在 2029-09-30 前完成过渡。变化要点：措辞更清晰，更强调领导力、质量文化与责任担当，风险与机遇表述更明确，新增附录 A 澄清关键术语与条款意图，并与其他管理体系标准保持更好对齐。",
        "date": "2026-09-23",
        "tags": ["official", "transition"]
    },
    {
        "source": "Global ACI",
        "url": "https://global-aci.org/en/news/global-aci-publishes-transition-requirements-for-iso-90012026",
        "title": "Global ACI 正式发布 ISO 9001:2026 过渡要求 — 强制性文件 TECH-3-TR 2029-09-30 (M)",
        "summary": "原 IAF 职能承接方 Global ACI（国际认可合作组织）已发布强制性文件 Global ACI-TECH-3-TR 2029-09-30 (M)《Transition Requirements for ISO 9001:2026》，签发日 2026-09-04、实施日 2026-09-16，为认可机构与获认可认证机构提供从 ISO 9001:2015（含 Amd 1:2024）向新版过渡的时间表，对 Global ACI MRA 签署方及其认可认证机构具强制性。核心期限：认可机构最迟 2027-03-31 具备评审能力；认证机构 2027-06-30 前提交过渡声明；认可机构过渡决定 2027-09-30 前完成；2028-03-31 起新发/初次认可认证仅限 ISO 9001:2026；现有 2015 版获证组织最迟 2029-09-30 完成过渡，可在例行监督或再认证审核中完成，也可另做专项过渡审核。全球逾百万张获认可 ISO 9001 证书需在此统一时间框架下完成转换。",
        "date": "2026-09-16",
        "tags": ["official", "transition"]
    },
    {
        "source": "ISO",
        "url": "https://www.iso.org/news/2026/09/ISO9001-2026",
        "title": "ISO 9001:2026 正式发布 — 全球最广泛应用质量管理标准迎来第六版",
        "summary": "ISO 于 2026 年 9 月 16 日在日内瓦宣布 ISO 9001:2026《质量管理体系 — 要求》正式发布，取代 ISO 9001:2015。新版更强调领导力、质量文化与道德行为，对风险和机遇的考虑给出更清晰的说明，采用最新协调结构（HS）以便与其他管理体系整合，并新增附录 A 阐释条款意图。ISO 秘书长 Sergio Mujica 称其为质量管理「黄金标准」的里程碑。ISO 9001 还将纳入 ISO 首批数字化增强内容，自 2026 年 10 月 1 日起提供。",
        "date": "2026-09-16",
        "tags": ["official", "revision"]
    },
    {
        "source": "ISO",
        "url": "https://www.iso.org/standard/88464.html",
        "title": "ISO 9001:2026（第 6 版）标准页面 — 修订全生命周期节点可查",
        "summary": "ISO 官网 ISO 9001 页面显示第 6 版（Edition 6，2026-09），将取代 ISO 9001:2015。关键节点：DIS 注册 2025-06-30、DIS 投票启动 2025-08-27、投票结束 2025-11-20、DIS 获批转 FDIS 2026-04-15、FDIS 投票启动 2026-05-14、投票结束 2026-07-10、进入出版阶段（60.00）。提示：截至 2026-09-22 查询时该页面仍显示「出版中 · 最终制作步骤（最长约七周）」，最终出版阶段 60.60 待 ISO 更新。",
        "date": "2026-09-16",
        "tags": ["official"]
    },
    {
        "source": "ISO",
        "url": "https://www.iso.org/quality-management/iso-9001-2026",
        "title": "ISO 官方解读：ISO 9001:2026 要点须知 — 变化、不变与过渡安排",
        "summary": "ISO 官方说明新版已成为现行版本并取代 2015 版，条款结构维持协调结构不变。重点变化：第 6.1 条更清晰区分风险与机遇；第 7.3 条新增对质量文化与道德行为的意识要求；新增附录 A 澄清关键概念、术语与条款意图。获证组织有三年过渡期，无需重新走一遍认证流程，具体时间由认证机构沟通。ISO 建议先做差距分析，再更新过程与成文信息，并让各层级人员理解变化。",
        "date": "2026-09-16",
        "tags": ["official", "analysis", "transition"]
    },
    {
        "source": "ISO/TC 176/SC 2",
        "url": "https://committee.iso.org/sites/tc176sc2/home/news/content-left-area/news-and-updates/news-1.html",
        "title": "ISO/FDIS 9001 以压倒性国际支持获批 — 确认 9 月 16 日出版",
        "summary": "ISO/TC 176/SC 2 于 2026-08-07 公告：ISO/FDIS 9001 获得压倒性国际支持通过，第六版 ISO 9001 计划于 2026-09-16 出版，并向 WG 29 召集人、支持团队及全体成员为这一全球质量管理界里程碑所作的贡献致谢。",
        "date": "2026-08-07",
        "tags": ["official", "revision"]
    },
    {
        "source": "NSF",
        "url": "https://www.nsf.org/knowledge-library/iso-90012026-published-on-september-16-2026-what-quality-leaders-need-to-know",
        "title": "NSF：ISO 9001:2026 将于 9 月 16 日发布 — 质量负责人须知",
        "summary": "NSF 技术方案经理 Marco Brunato 撰文：ISO 已公布 ISO 9001:2026 于 2026-09-16（周三）发布。新版是演进而非革命，体系成熟的组织无需大改；重点强化质量文化、道德行为、风险管理、组织知识与气候相关考虑。2015 版获证组织预计有约三年过渡期，可结合既有认证周期完成转换，提早规划者过渡更顺、受益更快。",
        "date": "2026-08-07",
        "tags": ["analysis", "transition"]
    },
    {
        "source": "ISTO",
        "url": "https://www.isto.ch/pt/insights/iso9001-2026-changes",
        "title": "ISO 9001:2026 变化解析：质量文化、气候变化与扩展的附录 A",
        "summary": "ISTO 于 2026-06-22 发布的解读：发布日为 2026-09-16，三年过渡期预计至 2029 年 9 月，正式时长待认可机构确认。值得注意的组织变更：IAF 职能自 2026-01-01 起由 Global Accreditation Cooperation Incorporated（Global ACI）承接，过渡期的正式安排将由该机构公布。2015 版证书在整个过渡期内持续有效，企业因此有真正的时机选择空间。",
        "date": "2026-06-22",
        "tags": ["analysis", "transition"]
    },
    {
        "source": "标准知多点 / 江苏省钢铁行业协会",
        "url": "http://www.jsgt.org.cn/index.php/Home/Index/art/a_id/38532.html",
        "title": "国家标准《质量管理体系 要求》启动修订 — 拟等同采用 ISO 9001:2026（中文）",
        "summary": "市场监管总局标准技术管理司就 153 项拟立项国家标准征求意见，其中《质量管理体系 要求》拟修订，等同采用 ISO 9001:2026，代替现行 GB/T 19001-2016。该标准由 TC151（全国质量管理和质量保证标准化技术委员会）归口，国家标准委主管，中国标准化研究院牵头起草，项目周期 10 个月，意见征集截止 2026-08-06。中文要点：强化最高管理者牵头落实道德与诚信，新增质量文化建设内容，更关注气候变化因素，风险与机遇拆分为两个独立条款，附录新增新兴技术管控内容，并以「可获得」取代「保持 / 保留」的成文信息表述。",
        "date": "2026-07-10",
        "tags": ["cn", "revision"]
    },
    {
        "source": "9001Simplified",
        "url": "https://www.9001simplified.com/learn/next-iso-9001-revision.php",
        "title": "ISO 9001:2026 修订完整时间线 — DIS 批准至 FDIS 发布",
        "summary": "ISO 9001:2026 修订进入最后阶段。DIS 于 2025 年 8 月发布并以 97% 支持率通过，2026 年 2 月墨西哥城会议达成技术共识，FDIS 于 2026 年 7 月获批，正式版预计 2026 年 9 月发布。3 年过渡期同步开启。",
        "date": "2026-07-15",
        "tags": ["revision", "official"]
    },
    {
        "source": "Core Business Solutions",
        "url": "https://www.thecoresolution.com/iso-9001-2026-revision-explained",
        "title": "ISO 9001:2026 修订深度解读 — 伦理与诚信、数字化、供应链韧性",
        "summary": "新版 ISO 9001 将整合伦理与诚信到领导力实践，强化风险管理与供应链韧性，增加可持续性和社会责任的明确要求。核心结构保持 HS（协调结构），与 ISO/IEC 27001:2022 对齐。",
        "date": "2025-12-10",
        "tags": ["analysis", "revision"]
    },
    {
        "source": "SGS",
        "url": "https://www.sgs.com/en/showcases/iso-9001-2026-key-updates-and-transition-guidance",
        "title": "ISO 9001:2026 关键更新与过渡指南 — SGS 官方解读",
        "summary": "新版维持 Annex SL 结构，融入质量文化和道德行为要求。FDIS 已于 2026 年 5 月发布，正式版 9 月发布，过渡期至 2029 年 9 月。建议组织尽早开始差距分析。",
        "date": "2026-06-15",
        "tags": ["transition", "official"]
    },
    {
        "source": "DNV",
        "url": "https://www.dnv.us/assurance/Management-Systems/new-iso/transition/iso-9001-revision",
        "title": "ISO 9001:2026 修订：变化内容与过渡规划 — DNV 指南",
        "summary": "DNV 预计新版于 2026 年秋季发布。DIS 阶段于 2025 年 8 月底完成，各国成员体提交意见后工作组在 2026 年初进行处置。新版在风险管理、组织知识和变革管理方面有显著调整。",
        "date": "2026-03-20",
        "tags": ["revision", "transition"]
    },
    {
        "source": "Intertek",
        "url": "https://www.intertek.com/assurance/iso-9001/iso-9001-2026-key-updates-transition-guidance",
        "title": "ISO 9001:2026 关键更新与过渡指南 — Intertek 解读",
        "summary": "新版强调数字化与智能系统（AI、数据分析、自动化）、风险与供应链监督、伦理与组织治理、以及与 ESG 期望的对齐。预计 2026 年 9 月发布，约 3 年过渡期。",
        "date": "2026-05-10",
        "tags": ["analysis", "transition"]
    },
    {
        "source": "Quality Magazine",
        "url": "https://www.qualitymag.com/articles/99324-iso-9001-in-2026-whats-changingand-how-as9100-ia9100-iatf-16949-nist-and-cmmc-fit-together",
        "title": "ISO 9001:2026 与 AS9100/IA9100、IATF 16949 的联动变化",
        "summary": "2026 年将迎来质量与合规标准的重大交汇。AS9100 将更名为 IA9100 并与 ISO 9001:2026 同步；IATF 16949 也在现代化更新。美国国防供应商面临 NIST 和 CMMC 的额外要求。",
        "date": "2026-04-05",
        "tags": ["analysis", "revision"]
    },
    {
        "source": "Smithers",
        "url": "https://www.smithers.com/resources/2026/january/iso-9001-news-preparing-for-the-2026-revision",
        "title": "ISO 9001 新闻：2026 修订准备与气候变化修正案",
        "summary": "2026 修订将强化协调结构（HS）以确保跨标准术语一致性，对整合管理体系（IMS）是利好。2024 年 2 月的气候行动修正案（Amd 1:2024）已立即生效，无需过渡期。",
        "date": "2026-01-25",
        "tags": ["revision", "analysis"]
    },
    {
        "source": "ISO 27001 中文网",
        "url": "http://www.iso27001.org.cn/fuwu/iso/iso9001/show_988.html",
        "title": "ISO 9001:2026 版标准的重要内容和变化（中文）",
        "summary": "11 项关键变化：道德与诚信、使命愿景价值观和质量文化、气候变化、风险与机遇概念更新、新兴技术（AI/元宇宙/VR/聊天机器人）、成文信息可获得性、QA 角色提升、相关方沟通、顾客体验扩展、服务与产品区别。",
        "date": "2024-12-10",
        "tags": ["cn", "revision"]
    },
    {
        "source": "ISO",
        "url": "https://www.iso.org/standard/62085.html",
        "title": "ISO 9001:2015 现行标准页面 — ISO 官方",
        "summary": "ISO 9001:2015 现行版本。ISO/TC 176/SC 2 正在推进 2026 版修订，新版预计 2026 年 9 月发布。全球应用最广泛的质量管理体系标准，超过 100 万组织获认证。",
        "date": "2026-06-01",
        "tags": ["official"]
    },
    {
        "source": "IAF",
        "url": "https://iaf.nu/",
        "title": "IAF 预期发布 ISO 9001:2026 过渡安排指南",
        "summary": "国际认可论坛（IAF）将在 ISO 9001:2026 正式发布后公布过渡安排。业界预期过渡期为 3 年（至 2029 年 9 月），与以往主要修订的过渡政策保持一致。",
        "date": "2026-07-01",
        "tags": ["official", "transition"]
    },
    {
        "source": "Bureau Veritas Italia",
        "url": "https://www.bureauveritas.it/newsroom/bureau-veritas-italia-ottiene-laccreditamento-la-nuova-iso-90012026",
        "title": "Bureau Veritas Italia 获 ACCREDIA 认可转换批准 — 可签发 ISO 9001:2026 认可证书",
        "summary": "意大利认证机构 Bureau Veritas Italia 于 2026-11-17 宣布，已获得 ACCREDIA 对其认可范围向 UNI EN ISO 9001:2026 转换的批准，可以按新版签发认可认证证书。该决议由 ACCREDIA 认证与检验行业认可委员会（CSA CI）在 2026-11-16 会议上通过。这是公开可查的首批「认可机构完成对认证机构转换决定」实例之一，标志转换从文件要求进入实际签发阶段。对企业侧的实务含义：在 ACCREDIA 体系下，只有认证机构的认可转换获批后，其 2026 版证书才能作为认可证书使用；参与招标或供应商准入时，应直接向认证机构索取该转换决议或其认可范围的书面证明，而不只是看宣传材料。",
        "date": "2026-11-17",
        "tags": ["official", "transition"]
    },
    {
        "source": "NSAI（爱尔兰国家标准机构）",
        "url": "https://www.nsai.ie/about/news/i.s-en-iso-90012026-the-latest-standard-for-quality-management/",
        "title": "爱尔兰 NSAI 发布 I.S. EN ISO 9001:2026 — 欧洲 EN 版本落地",
        "summary": "爱尔兰国家标准机构 NSAI 于 2026-11-16 发布 I.S. EN ISO 9001:2026《质量管理体系 — 要求》，即该标准的欧洲 EN 版本在爱尔兰的国家采用。NSAI 将本次修订概括为针对性更新：风险与机遇的指南更清晰，更强调领导力、组织文化与道德；以新的附录 A 作为说明性指南，澄清术语与条款意图，帮助组织理解与应用；采用最新协调结构，便于与其他管理体系标准整合。对以 EN 版本作为认证依据的欧洲组织而言，这意味着认证所依据的标准文本已就位，接下来可与认证机构确认过渡审核的时间安排；而认可层面的节奏仍受各认可机构（如 DAkkS、UKAS、ACCREDIA）的转换决定约束。",
        "date": "2026-11-16",
        "tags": ["revision", "official"]
    },
    {
        "source": "NQA（英国认证机构）",
        "url": "https://www.nqa.com/en-gb/resources/news/new-iso-9001-2026-gap-guide-now-available",
        "title": "英国 NQA 发布 ISO 9001:2015→2026 差距指南 — 正争取 UKAS 新版认可",
        "summary": "英国认证机构 NQA 于 2026-11-10 发布《ISO 9001:2015 到 ISO 9001:2026 差距指南》，按条款顺序说明变化出现在哪里，重点覆盖质量文化、道德行为、风险与机遇、持续改进，以及气候变化等相关修订，帮助组织识别现有质量管理体系中需要复核或更新的部分，可作为过渡前早期差距评估的输入。NQA 同时说明，其正在申请 UKAS 对 ISO 9001:2026 的认可，获批后将另行公告；在此之前客户应维持现有 2015 版认证，并利用过渡期理解新要求、准备体系。该指南配合 NQA 的客户差距分析工具使用，反映认证机构侧的动作已从「公告标准变化」转向「提供可操作工具」，组织可借此把过渡准备落到具体条款。",
        "date": "2026-11-10",
        "tags": ["transition", "analysis"]
    },
    {
        "source": "RvA（荷兰认可理事会）",
        "url": "https://www.rva.nl/en/nieuws/transistion-iso-9001",
        "title": "荷兰 RvA 发布过渡安排 — 认可范围扩展申请即日受理，须提交六类过渡证据",
        "summary": "荷兰认可理事会（RvA）于 2026-10-27 公布 ISO 9001:2015/AMD1 向 2026 版过渡的操作安排：认证机构须在 2027-09-30 前取得 2026 版认可；2015 版初次认证与再认证审核可开展至 2028-03-31；证书持有者可保持 2015 版至 2029-09-30。已获认可的认证机构可通过 Prisma 申请工具提交认可范围扩展申请，文件评审核定 4 小时，实施情况在扩展获批后的首次例行评审中核查，并须在 2029-09-30 前完成一次 2026 版审核的见证评审；认可范围将同时列明两个版本，2015 版注明有效期至 2029-09-30。申请须附六类材料：覆盖过渡的内审报告、覆盖过渡的管理评审、新版变化差距分析、基于差距分析的行动计划、向客户沟通变更的方案、审核员与认证决定人员的培训证据。RvA 另明确：引用 ISO 9001 的行业专项认证方案不因引用而自动纳入本过渡政策，须由方案所有者评估并另行安排。",
        "date": "2026-10-27",
        "tags": ["official", "transition"]
    },
    {
        "source": "GUTcert（德国认证机构）",
        "url": "https://www.gut-cert.de/de/news-reader/news-2026-10-iso-9001-2026-veroeffentlicht-uebergangsfrist-und-aenderungen-im-ueberblick",
        "title": "德国 GUTcert：2026-10-01 起签发的 2015 版证书有效期一律截至 2029-09-30",
        "summary": "德国 DAkkS 体系认证机构 GUTcert 于 2026-10-27 发布过渡说明，给出企业侧最实用的一条硬约束：自 2026-10-01 起，ISO 9001:2015 的初次认证、再认证与变更证书只签发至 2029-09-30，即新证有效期被过渡期终点截断，企业不能指望新拿的 2015 版证书跑满三年。其余节点：2027-06-30 前认证机构须向认可机构提交过渡计划与必要证据；2027-09-30 前认可机构完成对认证机构的转换决定；自 2028-03-31 起不再签发 2015 版新证；2029-09-30 过渡期结束、2015 版证书失效。若单独实施过渡审核，目前安排的工时为现场 0.5 人日加准备与后续 0.5 人日；GUTcert 表示须待 DAkkS 确认其转换后方可签发 2026 版认可证书，具体日期尚未确定，但过渡审核在提交材料后即可先行开展。",
        "date": "2026-10-27",
        "tags": ["transition", "analysis"]
    },
    {
        "source": "HKAS（香港认可处）",
        "url": "https://www.itc.gov.hk/en/quality/hkas/doc/HKAS_Arrangement_accreditation_of_CB_body_for_transition_of_ISO_9001.pdf",
        "title": "香港 HKAS 公布 ISO 9001:2026 认可转换安排 — 即日起接受认证机构转换申请",
        "summary": "香港认可处（HKAS）于 2026 年 10 月发布《认证机构 ISO 9001:2026 转换认可安排》，以 Global ACI-TECH-3-TR 2029-09-30 (M) 为基础，适用于所有获 HKAS 认可的 ISO 9001:2015 管理体系认证机构，并宣布即日起接受认可转换申请，所有期限以 2026-09-30（发布月最后一日）起算。时间表：认证机构于 2027-06-30 前提交转换声明（附 ANNEX 模板）及支持文件；HKAS 于 2027-09-30 前完成对全部认证机构的转换决定；认证机构自 HKAS 对其作出转换决定后，方可开展 2026 版认可认证；2028-03-31 起不得再签发新的 2015 版证书，认证机构须据此安排初次一阶段与二阶段审核排期；客户转换（含发证）须在 2029-09-30 前完成。HKAS 同时明确，认证机构的 2015 版认可自 2029-09-30 起失效，此后新增认可活动只按 2026 版授予。",
        "date": "2026-10-27",
        "tags": ["official", "transition"]
    },
    {
        "source": "ANAB（美国 ANSI 国家认可委员会）",
        "url": "https://anab.qualtraxcloud.com/showdocument.aspx?ID=57679",
        "title": "ANAB 第 564 号 Heads Up — 启动 ISO 9001:2026 认可转换，认证机构 2027-06-30 前提交自我声明",
        "summary": "美国 ANAB 于 2026-10-09 发布 Heads Up 第 564 号，面向获认可及申请中的认证机构与 MS 认可评审员，正式启动 ISO 9001:2026 转换。转换采取「自我声明加支持性文件」方式：在 ANAB 的 Audeee 系统中，每家持有 ISO 9001:2015 认可的认证机构会在 2026 年度项目下获得一个符合性信息审查（CIR）子项目，符合性信息工作流于 2026-10-16 前发放，内含声明表与文件上传指引；提交截止 2027-06-30。关键约束：认证机构在自身认可转换完成（含 ANAB 作出转换决定并正式通知）之前，不得签发 ANAB 认可的 ISO 9001:2026 证书；现有 2015 版认可认证须在 2029-09-30 前完成转换；ANAB 将同步修订其质量管理体系认可规则 AR 20。对采购方而言，判断供应商证书是否「真认可」，要看认证机构是否已收到 ANAB 的转换通知，而非其是否已对外宣传可做新版。",
        "date": "2026-10-09",
        "tags": ["official", "transition"]
    },
    {
        "source": "Standards Australia / Standards New Zealand",
        "url": "https://www.standards.org.au/news/standards-australia-adopts-global-quality-standard-in-just-two-days",
        "title": "澳新发布 AS/NZS ISO 9001:2026 — 史上最快采纳，国际版发布后两天完成",
        "summary": "澳大利亚标准协会（Standards Australia）与新西兰标准组织联合发布 AS/NZS ISO 9001:2026（2026-09-18 出版），为 ISO 9001:2026 的等同采用，取代 AS/NZS ISO 9001:2016 及其 2024 修正案。ISO 国际版 2026-09-16 发布，澳新仅用两天完成正式采纳，为 Standards Australia 历史上最快的一次国际标准采纳；标准由联合技术委员会 QR-008 编制，澳方标准发展与认可委员会 2026-09-11 批准，新西兰标准批准委员会 2026-09-02 批准。新版要点：纳入部分管理体系术语与定义；引入质量文化与道德行为；风险与机遇明确分开，鼓励主动寻找创新与市场增长机会而非只做风险规避；强化变更管理；附录 A 说明性内容扩充，澄清术语与条款意图。该标准不额外增加要求，采购与合同引用时应注意其与国际版等同。",
        "date": "2026-09-18",
        "tags": ["revision", "official"]
    },
    {
        "source": "Cofrac（法国认可委员会）",
        "url": "https://www.cofrac.fr/actualites/actualites-et-evenements/systemes-de-management-de-la-qualite-transition-vers-la-norme-iso-9001-2026",
        "title": "法国 Cofrac 发布 ISO 9001:2026 过渡说明 — 2028-03-31 起初次认可认证只发新版，2015 版认可有效期截至今 2029-09-30",
        "summary": "法国认可委员会（Cofrac）于 2026-11-02 发布《质量管理体系：向 ISO 9001:2026 过渡》并挂出过渡说明 rev00（Note pour la transition vers l'ISO 9001:2026），适用于由 Cofrac 认可的认证机构，把 Global ACI 的强制性过渡要求落为法国层面的执行办法。背景：NF EN ISO 9001:2026 法文版已于 2026 年 9 月出版；Global ACI（2026 年起取代 IAF 与 ILAC）同期发布过渡要求，Cofrac 据此编写本说明。配套动作上，Cofrac 认可技术文件 CERT CEPE INF 07 已出至第 40 版、自 2026-11-03 起适用，正式把 NF EN ISO 9001:2026 纳入认证依据清单，并标注 NF EN ISO 9001:2015 有效期至 2029-09-30。对获证企业的实务含义：在法国/欧洲以 EN 版本为依据的认证，2015 版证书上印的到期日晚于 2029-09-30 的，实际效力仍以 2029-09-30 为上限，无需仅为改日期而重新换证；2028-03-31 之后初次认证与新增认可认证只能按 2026 版签发；转换可在监督审核、再认证审核或专项过渡审核中完成，具体排期由认证机构在自身认可转换完成后确认。",
        "date": "2026-11-02",
        "tags": ["official", "transition"]
    },
    {
        "source": "市场监管总局（SAMR）",
        "url": "https://www.samr.gov.cn/xw/sj/art/2026/art_80bec5296e88435fa9959cf49df420f8.html",
        "title": "市场监管总局：ISO 9001:2026 正式发布 — 我国 QMS 认证证书存量 102.56 万张，GB/T 19001 同步修订",
        "summary": "市场监管总局于 2026-11-05 发布题为《新版质量管理体系国际标准正式发布 质量管理体系认证开启全新升级周期》的官方消息，首次给出中国侧的基础数据：截至 2026 年 9 月底，我国质量管理体系认证证书存量 102.56 万张、获证组织 95.67 万家；国内对应国家标准 GB/T 19001 正在同步修订，将实现与国际标准全面接轨。总局把新版变化概括为三点：一是更突出质量文化与诚信建设，新增质量文化、职业道德与诚信经营要求，推动质量管理从「制度约束」转向「文化自觉」，并对认证审核关注点提出全新引导；二是新增外部环境风险管理理念，首次明确要求企业在质量管理中充分考虑气候变化等外部环境因素；三是优化风险机遇管理、强化变更管控，把风险与机遇明确拆分、分类精准管控，同时强化管理变更、工艺变更、流程变更的全过程管理。对培训与咨询业务的直接含义：这是中国主管部门对换版的公开定调，可作为对内宣贯与客户沟通的权威依据；同时说明国内换版节奏将由 GB/T 19001 落地与认证规则共同牵引，而非仅看国际版日期。",
        "date": "2026-11-05",
        "tags": ["cn", "official"]
    },
    {
        "source": "中国标准化研究院（CNIS）/ SAC/TC 151",
        "url": "https://www.cnis.ac.cn/bydt/bzyjzq/gbyjzq/202609/P020260922713471823744.pdf",
        "title": "GB/T 19001 修订征求意见稿与编制说明公开 — 等同采用 ISO 9001:2026，计划 2027-02-28 前报批，建议发布后设 6 个月过渡期",
        "summary": "中国标准化研究院网站公开了 GB/T 19001《质量管理体系 要求》修订的征求意见稿文本与《国家标准编制说明》（草案完成时间 2026-09-21）。编制说明要点：任务来源为《国家标准委关于下达 2026 年第八批推荐性国家标准计划的通知》，计划号 20264412-T-469，由 SAC/TC 151 提出并归口，项目周期 6 个月，计划于 2027-02-28 前完成报批；标准等同采用 ISO 9001:2026（IDT），代替 GB/T 19001—2016。与 2016 版相比的主要技术变化：新增 23 个管理体系标准核心术语与定义；增加质量文化与道德行为相关要求（集中于领导作用、人员意识、过程运行环境）；拆分风险与机遇表述并分别考虑应对措施；强化变更相关要求；扩充附录 A 解释性内容（不引入附加要求）；删除原附录 B，把 GB/T 19000 族引用信息并入附录 A 注释。编制说明还建议：鉴于本标准应用面广、涉及大量认证的平稳转换，建议发布后设置 6 个月过渡期，具体过渡期与实施日期以国家标准委公告为准。对国内培训与企业实施的含义：国标文本将与国际版技术内容一致，企业在等待国标期间即可按 ISO 9001:2026 做差距分析；同时应预判「国标发布 + 6 个月」这一国内节奏，与认证机构给出的 2029-09-30 国际过渡终点叠加排期。",
        "date": "2026-09-21",
        "tags": ["cn", "revision"]
    },
]


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def merge_news(manual, scraped):
    """合并去重，按日期降序。"""
    seen = set()
    merged = []
    for item in scraped + manual:
        if item["url"] not in seen:
            seen.add(item["url"])
            merged.append(item)
    merged.sort(key=lambda x: x["date"], reverse=True)
    return merged


def generate_html(news_data):
    """注入数据到 HTML 模板。"""
    if not os.path.exists(TEMPLATE_FILE):
        log(f"❌ 模板文件不存在: {TEMPLATE_FILE}")
        return False

    with open(TEMPLATE_FILE, "r", encoding="utf-8") as f:
        html = f.read()

    json_data = json.dumps(news_data, ensure_ascii=False)
    html = html.replace("__NEWS_DATA_PLACEHOLDER__", json_data)

    now = datetime.now(timezone(timedelta(hours=8)))
    update_str = now.strftime("%Y-%m-%d %H:%M CST")
    html = html.replace("__UPDATE_TIME__", update_str)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(html)

    log(f"✅ 生成 {OUTPUT_FILE} ({len(news_data)} 条新闻, 更新时间 {update_str})")
    return True


GH_IP_OVERRIDES = {
    # 2026-12-10 实测：本网络 github.com 的 DNS 答案 20.247.166.64 不可达（TCP 443 超时），
    # 而 20.205.243.166 可通；api.github.com 正常。故不改系统 hosts（需提权），
    # 改用本地 CONNECT 代理把 github.com 强制指向可用边缘 IP（保持 SNI=github.com）。
    "github.com": ["20.205.243.166", "140.82.114.5"],
}


def _start_ip_override_proxy():
    """启动本地 CONNECT 代理（仅本进程内），返回 (port, shutdown_callable) 或 (None, None)。"""
    try:
        import select
        import threading

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(20)
        port = srv.getsockname()[1]

        def _connect(host, hport):
            ips = GH_IP_OVERRIDES.get(host)
            if not ips:
                return socket.create_connection((host, hport), timeout=10)
            last = None
            for ip in ips:
                try:
                    return socket.create_connection((ip, hport), timeout=10)
                except Exception as e:
                    last = e
            raise last

        def _pump(a, b):
            try:
                while True:
                    r, _, _ = select.select([a, b], [], [], 60)
                    if not r:
                        break
                    for s in r:
                        data = s.recv(65536)
                        if not data:
                            return
                        (b if s is a else a).sendall(data)
            except Exception:
                pass
            finally:
                for s in (a, b):
                    try:
                        s.close()
                    except Exception:
                        pass

        def _handle(conn):
            try:
                buf = b""
                while b"\r\n\r\n" not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        conn.close()
                        return
                    buf += chunk
                head, rest = buf.split(b"\r\n\r\n", 1)
                parts = head.split(b"\r\n")[0].split(b" ")
                if len(parts) < 2 or parts[0].upper() != b"CONNECT":
                    conn.sendall(b"HTTP/1.1 405 Method Not Allowed\r\n\r\n")
                    conn.close()
                    return
                target = parts[1].decode()
                host, _, tport = target.rpartition(":")
                up = _connect(host, int(tport or 443))
                conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                if rest:
                    up.sendall(rest)
                _pump(conn, up)
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

        def _serve():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                threading.Thread(target=_handle, args=(c,), daemon=True).start()

        threading.Thread(target=_serve, daemon=True).start()

        def _shutdown():
            try:
                srv.close()
            except Exception:
                pass

        return port, _shutdown
    except Exception as e:
        log(f"⚠️ IP 兜底代理启动失败: {e}")
        return None, None


def git_commit_and_push(dry_run=False, no_push=False):
    """提交并推送。"""
    if dry_run:
        log("🔍 Dry-run 模式，跳过 git 操作")
        return True

    os.chdir(REPO_DIR)

    # 检查是否有变更
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True, text=True
    )
    if not result.stdout.strip():
        log("📭 没有变更，跳过 commit")
        return True

    subprocess.run(["git", "add", "index.html"], check=True)

    now = datetime.now(timezone(timedelta(hours=8)))
    msg = f"Auto-update: {now.strftime('%Y-%m-%d %H:%M CST')} — {len(json.loads(open(OUTPUT_FILE).read().split('NEWS_DATA = ')[1].split(';')[0]))} items"
    subprocess.run(["git", "commit", "-m", msg], check=True)
    log(f"📝 Commit: {msg}")

    if no_push:
        log("⏸️ 跳过 push（--no-push）")
        return True

    # Push —— 第一次走 git 配置（可能含本地代理 127.0.0.1:3067）
    # 若失败（典型原因：Karing 代理未启动，见 2026-09-19 事故），
    # 自动回退为「直连」再试一次（白天 GitHub 可直连），避免 commit 静默堆积。
    env_direct = dict(os.environ)
    for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "all_proxy"):
        env_direct.pop(k, None)
    env_direct["NO_PROXY"] = "*"
    env_direct["no_proxy"] = "*"
    attempts = []
    # 代理端口没在监听（Karing 未开）就别白等 30s
    proxy_cfg = subprocess.run(["git", "config", "--get", "http.proxy"],
                               capture_output=True, text=True).stdout.strip()
    proxy_alive = False
    if proxy_cfg:
        try:
            hostport = proxy_cfg.split("://")[-1].rstrip("/")
            host, port = hostport.rsplit(":", 1)
            with socket.create_connection((host, int(port)), timeout=1.5):
                proxy_alive = True
        except Exception:
            proxy_alive = False
    if proxy_alive:
        attempts.append((["git", "push", "origin", "main"], 60, "配置代理", None))
    else:
        log(f"ℹ️ 代理 {proxy_cfg or '(未配置)'} 未监听，直接走直连")
    # 直连重试 3 次：GitHub 443 时通时不通（2026-12-07 实测）
    for n in range(1, 4):
        attempts.append((["git", "-c", "http.proxy=", "-c", "https.proxy=", "push", "origin", "main"],
                         90, f"直连第{n}次", env_direct))
    last_err = ""
    for cmd, tmo, label, env in attempts:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=tmo, env=env)
        except subprocess.TimeoutExpired:
            last_err = f"{label} 超时({tmo}s)"
            log(f"⚠️ Push {last_err}，重试...")
            time.sleep(10)
            continue
        if result.returncode == 0:
            log(f"✅ Push 成功（{label}）")
            return True
        last_err = result.stderr.strip()
        log(f"⚠️ Push 失败（{label}）: {last_err[:200]}")
        time.sleep(10)

    # 兜底：本网络下 github.com 的 DNS 答案可能不可达（2026-12-10 实测），
    # 起一个进程内 CONNECT 代理把 github.com 强制指向可用边缘 IP 再试一次。
    port, shutdown = _start_ip_override_proxy()
    if port:
        proxy_url = f"http://127.0.0.1:{port}"
        log(f"🩺 启用 IP 兜底代理 {proxy_url}（github.com → {GH_IP_OVERRIDES['github.com'][0]}）")
        try:
            result = subprocess.run(
                ["git", "-c", f"http.proxy={proxy_url}", "-c", f"https.proxy={proxy_url}",
                 "push", "origin", "main"],
                capture_output=True, text=True, timeout=90)
            if result.returncode == 0:
                log("✅ Push 成功（IP 兜底代理）")
                return True
            last_err = result.stderr.strip()
            log(f"⚠️ Push 失败（IP 兜底代理）: {last_err[:200]}")
        except subprocess.TimeoutExpired:
            last_err = "IP 兜底代理 超时(90s)"
            log(f"⚠️ Push {last_err}")
        finally:
            shutdown()

    log(f"❌ Push 全部失败: {last_err[:200]}")
    log("   本地 commit 未丢失，下次运行会一并推送")
    return False


def _head_sha():
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip()
    except Exception:
        return ""


def verify_deployment(max_wait=180):
    """验证 GitHub Pages 是否真的部署了本次 commit（push ≠ 部署）。"""
    head = _head_sha()
    deadline = time.time() + max_wait
    last = "unknown"
    while time.time() < deadline:
        try:
            result = subprocess.run(
                ["gh", "api", f"repos/{GH_USER}/{GH_REPO}/pages/builds/latest"],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                data = json.loads(result.stdout)
                status = data.get("status", "unknown")
                commit = data.get("commit", "")
                last = status
                if status == "built" and (not head or commit == head):
                    log(f"🌐 Pages 部署确认: built @ {commit[:7]} → {PAGES_URL}")
                    return True
                if status == "errored":
                    log(f"❌ Pages 构建失败(errored) @ {commit[:7]} — 需新 commit 触发重建")
                    return False
                log(f"⏳ Pages 构建中: {status} @ {commit[:7]}（等待...）")
            else:
                log(f"⚠️ 无法查询 Pages 构建状态: {result.stderr.strip()[:150]}")
                return False
        except Exception as e:
            log(f"⚠️ 验证异常: {e}")
            return False
        time.sleep(15)

    log(f"⚠️ Pages 构建超时未确认（最后状态: {last}）")
    return False


def main():
    dry_run = "--dry-run" in sys.argv
    no_push = "--no-push" in sys.argv

    log("🚀 ISO 9001 News 部署流水线启动")
    log(f"   仓库: {GH_USER}/{GH_REPO}")
    log(f"   站点: {PAGES_URL}")

    # Step 1: 采集新闻（当前使用手动维护数据 + 网络采集占位）
    # TODO: 集成 web_extract 自动采集
    log("🔍 采集新闻...")
    scraped = []  # 后续接入 web_extract 动态采集
    news = merge_news(MANUAL_SOURCES, scraped)
    log(f"   手动维护: {len(MANUAL_SOURCES)} | 网络采集: {len(scraped)} | 合计: {len(news)}")

    # Step 2: 生成 HTML
    log("📄 生成 HTML...")
    if not generate_html(news):
        sys.exit(1)

    # Step 3: Git push
    log("📤 推送到 GitHub...")
    if not git_commit_and_push(dry_run=dry_run, no_push=no_push):
        log("⚠️ Push 失败，但 HTML 已生成")
        if not dry_run:
            sys.exit(1)

    # Step 4: 验证
    if not dry_run and not no_push:
        log("🔍 验证部署...")
        time.sleep(5)
        verify_deployment()

    log("🏁 完成")


if __name__ == "__main__":
    main()

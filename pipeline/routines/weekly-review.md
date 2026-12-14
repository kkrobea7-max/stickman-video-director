# Weekly review routine (for Claude Code)

Run once a week from the `pipeline/` folder.

---

1. Run `python3 -m vidpipe report` and read the new file in `work/reports/`.
2. If `work/tiktok_stats.csv` is missing or stale, ask the owner to paste the week's TikTok views (TikTok Studio, last 7 days) and save them as `job_id,views,likes,comments,shares`, then rerun the report.
3. Compare the top quarter with the bottom quarter: hook pattern, topic, length, first scene, posting time. Write 3 to 5 short findings to `work/insights.md` (newest at the top, dated), each one a rule for next week, for example "Hooks that open with a dollar figure beat questions 3 to 1".
4. Test one belief (be-ambitious, Depth). Pick the rule in `work/insights.md` with the least evidence and try to disprove it from the reports in `work/reports/`: count the videos on each side and compare their median views. Keep the rule only if the numbers hold, and write the counts beside it ("7 vs 5 videos, median 4.1k vs 1.9k views"). Drop it if they don't. Rules without numbers are guesses.
5. Suggest edits to `config.json` `ideas.keywords` (add the topics that won, drop the ones that flopped twice) and show them to the owner before changing the file.
6. The producer routine reads `work/insights.md` before writing scripts, so keep it short: at most 15 active rules.

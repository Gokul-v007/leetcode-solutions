
# LeetCode Solutions — Gokul V

Automated repository syncing accepted [LeetCode](https://leetcode.com/u/6XrM6J7Xkk/) solutions to [GitHub](https://github.com/Gokul-v007) via GitHub Actions and Python (zero external runtime dependencies).

## Progress

<!-- LEETCODE-STATS:START -->
**Profile:** [6XrM6J7Xkk](https://leetcode.com/u/6XrM6J7Xkk/) · **GitHub:** [Gokul-v007](https://github.com/Gokul-v007)

| Total Solved | Easy | Medium | Hard | Languages | Last Synced |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **0** | 0 | 0 | 0 | - | Pending first sync |

_No accepted submissions synced yet. Follow [SETUP.md](./SETUP.md) to connect your LeetCode session cookies and trigger the first sync._
<!-- LEETCODE-STATS:END -->

## Repository Structure

```text
.
├── .github/workflows/
│   ├── sync-leetcode.yml
│   └── ci.yml
├── solutions/
├── src/
├── tests/
├── sync_config.json
├── sync.py
└── SETUP.md
```

## Quick Commands

```bash
# Preview sync without writing files
python sync.py --dry-run

# Run full historical backfill locally
python sync.py --full

# Run unit tests
pytest -v
```

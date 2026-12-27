# Publish the Zippto Night Owl project

## 1. Push the project to a public GitHub repository

Create a new **public** repository (for example, `zippto-night-owl-analysis`). From the project folder, run:

```bash
git init
git add .
git commit -m "Complete Zippto Night Owl data analysis"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/zippto-night-owl-analysis.git
git push -u origin main
```

Replace `YOUR_GITHUB_USERNAME` with your GitHub username. Do not commit `.env`, API keys, passwords or virtual-environment folders. The supplied dataset is included in `data/source_dataset.zip` so the cleaning pipeline can be reproduced.

## 2. Deploy the dashboard on Streamlit Community Cloud

1. Sign in to Streamlit Community Cloud with GitHub.
2. Choose **Create app** and select the public repository.
3. Set the branch to `main` and the main file path to `app.py`.
4. Deploy. Streamlit installs the packages from `requirements.txt`.
5. Open the app URL and check the filters, KPI cards, city margin table and experiment summary.

The dashboard reads the processed CSVs committed in `data/`; it does not need a database connection at runtime. If you regenerate the analysis, commit the refreshed processed CSVs as well.

## 3. Share the report

Keep `Zippto_Night_Owl_Report.pdf` and `CFO_Memo_One_Page.pdf` in the repository. Link to them from the repository README or share the GitHub file URL alongside the deployed dashboard URL.

## 4. Final submission checklist

- [ ] Public GitHub repository opens without sign-in.
- [ ] Streamlit dashboard URL opens in an incognito/private browser.
- [ ] Dashboard filters and CSV download work.
- [ ] `answers_with_sql.md` contains the 12 answers and points to the SQL sections.
- [ ] The report PDF and one-page CFO memo open publicly.
- [ ] The final submission includes both the repository URL and dashboard URL.

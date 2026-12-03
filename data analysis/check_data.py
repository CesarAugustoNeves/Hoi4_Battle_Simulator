from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

CAMINHO_DATASET = Path(__file__).resolve().parent.parent / "dataset" / "dataset_treinamento_ia.csv"
df = pd.read_csv(CAMINHO_DATASET)

print(df.head())

colunas = df.columns.drop("victory")

grupos = df.groupby(list(colunas))["victory"].nunique()

conflitos = grupos[grupos > 1]

print("Combinações com resultados conflitantes:")
print(conflitos)

duplicados = df[df.duplicated(keep=False)]

print(duplicados)

colunas = df.columns.drop("victory")

duplicados = df[df.duplicated(subset=colunas, keep=False)]

print(duplicados)

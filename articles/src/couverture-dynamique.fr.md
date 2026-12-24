---
tldr: la couverture dynamique en delta-hedging fonctionne bien en théorie, mais les coûts de transaction, la volatilité stochastique et les contraintes de rebalancement la rendent bien plus complexe en pratique. Voici ce que j'ai appris pendant mon PFE avec EY.
---

## Introduction

Dans le cadre de mon projet de fin d'études à l'ECE Paris, réalisé en partenariat avec EY, j'ai travaillé sur la **modélisation et le pilotage de stratégies de couverture dynamique** appliquées aux portefeuilles d'assurance et bancaires.

L'objectif : comparer les modèles théoriques de hedging (Black-Scholes, Heston) avec les contraintes opérationnelles réelles : coûts de transaction, fréquence de rebalancement, et gestion du basis risk.

## Le cadre théorique

Le delta-hedging repose sur une idée simple : à chaque instant, on ajuste la quantité d'actif sous-jacent détenue pour neutraliser la sensibilité du portefeuille aux mouvements de prix.

::formula
Δ = ∂V/∂S = N(d₁)   où   d₁ = [ln(S/K) + (r + σ²/2)T] / (σ√T)
::

En théorie, avec un rebalancement continu et sans coûts de transaction, le P&L de la stratégie de couverture converge vers zéro. En pratique, c'est une autre histoire.

### Hypothèses clés du modèle

- **Volatilité constante** (rarement le cas en réalité)
- **Rebalancement continu** (impossible en pratique)
- **Pas de coûts de transaction** (significatifs sur les marchés réels)
- **Liquidité parfaite** (pas toujours disponible)

## Trois effets à connaître

Les chiffres du premier point viennent d'une simulation faite pour cet article, volontairement simple : la vente d'un call à trois mois, à la monnaie, dans le monde de Black-Scholes (volatilité constante de 20%, taux nul, 200 000 trajectoires). L'erreur de hedging est l'écart-type du résultat final. Ce ne sont pas des résultats du projet, ni des données de marché.

### 1. L'impact de la fréquence de rebalancement

Dans cette simulation, passer d'un rebalancement hebdomadaire à un rebalancement quotidien réduit l'erreur de hedging d'environ **53%** et augmente les montants échangés d'environ **125%**. C'est la règle de la racine carrée : cinq fois plus d'ajustements, une erreur divisée par √5 environ, des montants multipliés par √5 environ. Le bon rythme dépend donc du spread bid-ask et de la volatilité.

### 2. Volatilité stochastique vs implicite

Le delta dépend de la volatilité que l'on y met, implicite ou historique, et ce choix change l'erreur de couverture. Quand la volatilité bouge, un modèle à volatilité constante couvre mal, d'où l'intérêt des modèles à volatilité stochastique comme Heston.

### 3. Approche par seuil de delta

Une autre règle consiste à ne rebalancer que lorsque le delta s'est assez éloigné de sa cible, plutôt qu'à fréquence fixe. Le seuil se choisit selon les coûts ; celui de l'exemple, 0.05, n'est qu'une illustration.

```
# Exemple simplifié de rebalancement par seuil
def should_rebalance(current_delta, target_delta, threshold=0.05):
    return abs(current_delta - target_delta) > threshold

# Boucle de hedging
for t in range(1, T):
    new_delta = bs_delta(S[t], K, sigma, T-t, r)
    if should_rebalance(portfolio_delta, new_delta):
        trade_quantity = new_delta - portfolio_delta
        execute_trade(trade_quantity)
        portfolio_delta = new_delta
        transaction_costs += abs(trade_quantity) * spread
```

## Leçons tirées

> Le modèle parfait n'existe pas : le vrai skill d'un quant, c'est de comprendre où et comment son modèle va casser.

Ce projet m'a appris que le passage de la théorie à la pratique en finance quantitative ne se résume pas à implémenter une formule. Il faut comprendre les contraintes opérationnelles, les coûts cachés, et surtout être capable de quantifier l'incertitude de ses propres modèles.

Si ce sujet vous intéresse, n'hésitez pas à me contacter, je suis toujours partant pour en discuter !

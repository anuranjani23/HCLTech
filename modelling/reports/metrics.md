# Classification results

| Set | n | Majority acc | Keyword rules acc / F1 | TF-IDF + LR acc / macro-F1 | Urgency acc | High recall | Intent acc | Gate flag rate | Errors sent to human |
|---|---|---|---|---|---|---|---|---|---|
| test | 178 | 0.36 | 0.708 / 0.682 | **0.961 / 0.961** | 0.97 | 1.0 (42) | 0.994 | 0.079 | 7/7 |
| seed_test | 40 | 0.5 | 0.825 / 0.78 | **0.95 / 0.927** | 1.0 | 1.0 (14) | 0.944 | 0.1 | 2/2 |

## test: per class

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Network | 0.98 | 0.95 | 0.97 | 64 |
| Billing | 0.93 | 0.97 | 0.95 | 29 |
| Recharge | 1.00 | 1.00 | 1.00 | 27 |
| Activation | 1.00 | 1.00 | 1.00 | 28 |
| Other | 0.87 | 0.90 | 0.89 | 30 |

Confusion matrix (rows = true, columns = predicted: Network, Billing, Recharge, Activation, Other)
```
Network     [61, 0, 0, 0, 3]
Billing     [0, 28, 0, 0, 1]
Recharge    [0, 0, 27, 0, 0]
Activation  [0, 0, 0, 28, 0]
Other       [1, 2, 0, 0, 27]
```

By language: English 0.942 (n=86), Hindi 0.96 (n=25), Hinglish 0.985 (n=67)

Example errors:

- `C-G01-0669` true **Other**, predicted Billing (0.37, flagged): phone me kuch dikkat hai, koi dekho
- `C-G01-0681` true **Billing**, predicted Other (0.76, flagged): why is this happening every time
- `C-G01-0690` true **Network**, predicted Other (0.71, flagged): why is this happening evey time
- `C-G01-0697` true **Network**, predicted Other (0.34, flagged): कुछ भी काम नहीं कर रहा है. अकाउंट [ACCOUNT]
- `C-G01-0700` true **Network**, predicted Other (0.53, flagged): something wrong with my account, plz check asap

## seed_test: per class

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Network | 0.95 | 1.00 | 0.98 | 20 |
| Billing | 1.00 | 0.83 | 0.91 | 6 |
| Recharge | 1.00 | 1.00 | 1.00 | 5 |
| Activation | 1.00 | 1.00 | 1.00 | 5 |
| Other | 0.75 | 0.75 | 0.75 | 4 |

Confusion matrix (rows = true, columns = predicted: Network, Billing, Recharge, Activation, Other)
```
Network     [20, 0, 0, 0, 0]
Billing     [0, 5, 0, 0, 1]
Recharge    [0, 0, 5, 0, 0]
Activation  [0, 0, 0, 5, 0]
Other       [1, 0, 0, 0, 3]
```

By language: English 0.875 (n=16), Hindi 1.0 (n=8), Hinglish 1.0 (n=16)

Example errors:

- `C-B01-016` true **Other**, predicted Network (0.6, flagged): need help pls call back
- `C-B01-018` true **Billing**, predicted Other (0.5, flagged): something wrong with my account, plz check

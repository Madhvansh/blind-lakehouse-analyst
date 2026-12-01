# Results

Written by `python -m analysis.report`. Every number comes from the run logs in `runs/`.

## 0. Facts about the data that shaped the design

```
store_sales: 288,464 rows; 21 of 23 columns have empty values, between 4.45% and 4.53% of rows each (keys such as ss_sold_date_sk included)
total store revenue from the sales table alone:      526778604.61
the same total after a join to the calendar table:   514226319.12
sales rows with no date, lost by that join:          12,926
rows where marital status = 'Married': 0   where it = 'M': 38,416   (no error either way)
```

## 1. Free-tier batches of 36 questions. phase1 = one key, 4 workers. phase1_4keys = four keys, 2 workers. phase1_one_worker = the control: Phase 1 code, one key, 1 worker. fix_rate_limit and final = one key, 4 workers

```
-- analysis/08_batches_side_by_side.sql over phase1, phase1_4keys, phase1_one_worker, fix_rate_limit, final
batch              questions  reached  wrong  needless_refusal  answered_unanswerable  failed  model_calls  tokens_in  tokens_out  run_seconds
-----------------  ---------  -------  -----  ----------------  ---------------------  ------  -----------  ---------  ----------  -----------
final              36         30       6      0                 0                      0       70           82238      25055       2811.0     
fix_rate_limit     36         26       7      3                 0                      0       65           68772      25014       3276.0     
phase1             36         19       3      0                 0                      14      52           42429      17231       1468.0     
phase1_4keys       36         24       8      0                 0                      4       65           68665      24592       261.0      
phase1_one_worker  36         28       8      0                 0                      0       67           72637      27008       670.0      
```

## 1b. How each failed run failed

```
-- analysis/13_how_runs_failed.sql over phase1, phase1_4keys, phase1_one_worker, fix_rate_limit, final
batch         id   step       status  gave_up_on_attempt  refusals_before  run_file               
------------  ---  ---------  ------  ------------------  ---------------  -----------------------
phase1        q02  write_sql  429     6                   5                20261201-202653-267-q02
phase1        q03  write_sql  429     6                   5                20261201-202653-269-q03
phase1        q06  write_sql  429     6                   6                20261201-202727-171-q06
phase1        q08  write_sql  429     6                   6                20261201-202802-551-q08
phase1        q09  write_sql  429     6                   7                20261201-202829-763-q09
phase1        q10  write_sql  429     6                   6                20261201-202830-336-q10
phase1        q14  write_sql  429     6                   6                20261201-202929-950-q14
phase1        q18  write_sql  429     6                   5                20261201-203010-836-q18
phase1        q19  write_sql  429     6                   5                20261201-203029-244-q19
phase1        q20  write_sql  429     6                   7                20261201-203040-935-q20
phase1        q23  write_sql  429     6                   6                20261201-203122-154-q23
phase1        q24  write_sql  429     6                   8                20261201-203123-612-q24
phase1        q25  write_sql  429     6                   6                20261201-203130-566-q25
phase1        q30  plan       429     6                   5                20261201-203222-777-q30
phase1_4keys  q08  write_sql  429     6                   7                20261201-203513-373-q08
phase1_4keys  q10  write_sql  429     6                   7                20261201-203519-367-q10
phase1_4keys  q26  write_sql  429     6                   5                20261201-203627-859-q26
phase1_4keys  q30  write_sql  429     6                   5                20261201-203643-215-q30
```

## 1c. The code version each run recorded

```
-- analysis/14_code_stamp.sql over phase1, final
batch   code           runs
------  -------------  ----
final   582127b        36  
phase1  37e8bba+dirty  36  
```

## 2. Where the time of those batches went

```
-- analysis/02_where_time_goes.sql over phase1, phase1_4keys, phase1_one_worker, fix_rate_limit, final
batch              runs  run_seconds  refusals_429  seconds_waiting_after_refusal  seconds_waiting_for_budget  seconds_in_model  seconds_in_engine  percent_waiting
-----------------  ----  -----------  ------------  -----------------------------  --------------------------  ----------------  -----------------  ---------------
final              36    2811.0       0             0.0                            2677.0                      131.0             2.5                95.0           
fix_rate_limit     36    3276.0       0             0.0                            3160.0                      115.0             1.3                96.0           
phase1             36    1468.0       135           1320.0                         0.0                         105.0             0.6                90.0           
phase1_4keys       36    261.0        61            145.0                          0.0                         100.0             1.0                56.0           
phase1_one_worker  36    670.0        79            545.0                          0.0                         109.0             1.3                81.0           
```

## 2b. Wall-clock time of the one-key batches against what the provider's limit alone needs

```
-- analysis/12_wall_clock.sql over phase1, phase1_one_worker, fix_rate_limit, final
batch              model_calls  tokens  refusals_429  wall_minutes  minutes_the_limit_alone_needs
-----------------  -----------  ------  ------------  ------------  -----------------------------
final              70           107293  0             12.6          12.4                         
fix_rate_limit     65           93786   0             14.3          10.7                         
phase1             52           59660   135           6.4           6.5                          
phase1_one_worker  67           99645   79            11.2          11.5                         
```

## 2c. One failed Phase 1 run, line by line

```
-- analysis/15_one_failed_run_line_by_line.sql over phase1
log_file                       retry_seq  attempt  waited_s  sibling_calls_accepted  which                          
-----------------------------  ---------  -------  --------  ----------------------  -------------------------------
20261201-202802-551-q08.jsonl  2          1        9.5       0                                                      
20261201-202802-551-q08.jsonl  7          1        19.4      1                       q07 seq 10                     
20261201-202802-551-q08.jsonl  8          2        16.6      2                       q09 seq 4, q10 seq 3           
20261201-202802-551-q08.jsonl  9          3        19.7      3                       q11 seq 3, q11 seq 8, q12 seq 3
20261201-202802-551-q08.jsonl  10         4        16.6      2                       q12 seq 8, q13 seq 3           
20261201-202802-551-q08.jsonl  11         5        14.6      2                       q13 seq 8, q14 seq 3           
```

## 3. Bug 1, hypothesis 1 (killed): the retry ignores the provider's wait hint

```
-- analysis/06_rate_limit_hint_was_obeyed.sql over phase1
batch   first_retries  shortest_wait_s  average_wait_s  longest_wait_s  waits_of_2s_or_less
------  -------------  ---------------  --------------  --------------  -------------------
phase1  50             1.0              8.0             22.4            3                  
```

## 4. Bug 1, hypothesis 3 (confirmed): parallel runs spend the refill a waiting run needs

```
-- analysis/07_siblings_spent_the_refill.sql over phase1, phase1_4keys
batch         waits  waits_where_a_sibling_got_in  sibling_calls_per_wait
------------  -----  ----------------------------  ----------------------
phase1        135    94                            0.99                  
phase1_4keys  61     14                            0.49                  
```

## 5. Bug 2 evidence: what Phase 1 plans named before any column was looked up

```
plans written before any column lookup: 59
  every table of the reference query was picked: 52 of 59
  plans that name real columns they were never sent: 30 of 59 (90 column names)
  names in plans that do not exist in the lakehouse: 59, for example q01:d_month, q01:d_month_name, q01:date_sk, q01:i_manufacturer, q01:i_manufacturer_id, q01:item_sk, q03:brand_id, q03:brand_name
```

## 6. Feature evidence: Phase 1 answers that used a text value the data does not hold

```
phase1 q04  wrong    answered: 'The query returned no rows.'
      not in the data: s_manager = '1'
phase1 q26  correct  answered: 'tn_customer_count = 274'
      not in the data: ca_state = 'Tennessee'
phase1_4keys q02  wrong    answered: 'The query returned no rows.'
      not in the data: d_quarter_name = 'Q2'
phase1_4keys q03  wrong    answered: 'The query returned no rows.'
      not in the data: s_manager = '8'
phase1_4keys q06  wrong    answered: 'total_quantity = None'
      not in the data: ca_state = 'California'; ca_state = 'Colorado'; ca_state = 'Kentucky'; ca_state = 'Minnesota'; ca_state = 'Mississippi'; ca_state = 'Ohio'; ca_state = 'Oregon'; ca_state = 'Texas'; ca_state = 'Virginia'; cd_education_status = 'Four-year Degree'; cd_education_status = 'Some College'; cd_education_status = 'Two-year Degree'; cd_marital_status = 'Divorced'; cd_marital_status = 'Married'; cd_marital_status = 'Single'

42 answered runs in ['phase1', 'phase1_4keys']; 5 used a text value the data does not hold: {'wrong': 4, 'correct': 1}
```

## 7. The same check after the plan fix and before the guard

```
plan_r1 q02  wrong    answered: 'The query returned no rows.'
      not in the data: d_quarter_name = 'Q2'
plan_r1 q06  wrong    answered: 'total_quantity = None'
      not in the data: ca_state = 'California'; ca_state = 'Colorado'; ca_state = 'Kentucky'; ca_state = 'Minnesota'; ca_state = 'Mississippi'; ca_state = 'Ohio'; ca_state = 'Oregon'; ca_state = 'Texas'; ca_state = 'Virginia'; cd_education_status = 'Some College'
plan_r1 q23  wrong    answered: 'total_units = None'
      not in the data: d_quarter_name = 'Q4'
plan_r1 q24  wrong    answered: 'The query returned no rows.'
      not in the data: d_quarter_name = 'Q4'
plan_r1 q27  correct  answered: 'preferred_customer_count = 4759'
      not in the data: c_preferred_cust_flag = '1'
plan_r2 q06  wrong    answered: 'total_quantity = None'
      not in the data: ca_state = 'California'; ca_state = 'Colorado'; ca_state = 'Kentucky'; ca_state = 'Minnesota'; ca_state = 'Mississippi'; ca_state = 'Ohio'; ca_state = 'Oregon'; ca_state = 'Texas'; ca_state = 'Virginia'; cd_education_status = 'Four-year'; cd_education_status = 'Some-college'; cd_education_status = 'Two-year'; cd_marital_status = 'Divorced'; cd_marital_status = 'Married'; cd_marital_status = 'Single'
plan_r2 q23  wrong    answered: 'total_units = None'
      not in the data: d_quarter_name = 'Q4'
plan_r2 q24  wrong    answered: 'The query returned no rows.'
      not in the data: d_quarter_name = 'Q4'
plan_r3 q06  wrong    answered: 'total_quantity = None'
      not in the data: cd_education_status = 'Four-year Degree'; cd_education_status = 'Some College'; cd_education_status = 'Two-year Degree'
plan_r3 q23  wrong    answered: 'total_units = None'
      not in the data: d_quarter_name = 'Q4'
plan_r3 q26  correct  answered: 'tn_customer_count = 274'
      not in the data: ca_state = 'Tennessee'

90 answered runs in ['plan_r1', 'plan_r2', 'plan_r3']; 11 used a text value the data does not hold: {'wrong': 9, 'correct': 2}
```

## 8. Versions compared, three runs of 36 questions each, same model on the paid route

```
-- analysis/10_versions_compared.sql over base_r1, base_r2, base_r3, plan_r1, plan_r2, plan_r3, final_r1, final_r2, final_r3, loop_r1, loop_r2, loop_r3, values_shown_r1, values_shown_r2, values_shown_r3, small_model_r1, small_model_r2, small_model_r3
version                                     runs  reached  wrong  needless_refusal  failed  model_calls_per_question  input_tokens_per_question  output_tokens_per_question
------------------------------------------  ----  -------  -----  ----------------  ------  ------------------------  -------------------------  --------------------------
1 phase 1 steps                             108   82       23     3                 0       1.87                      2063.0                     732.0                     
2 plan after lookup                         108   84       24     0                 0       1.83                      2000.0                     590.0                     
3 plus text-value guard (shipped)           108   93       14     1                 0       1.91                      2205.0                     645.0                     
4 free tool loop                            108   64       20     18                6       4.35                      4533.0                     998.0                     
5 values shown (experiment)                 108   95       13     0                 0       1.89                      2276.0                     629.0                     
6 shipped agent, smaller model gpt-oss-20b  108   74       28     2                 3       1.85                      2069.0                     1247.0                    
```

## 9. Question by question: what each change fixed and what it broke

```
-- analysis/09_question_by_question.sql over base_r1, base_r2, base_r3, plan_r1, plan_r2, plan_r3, final_r1, final_r2, final_r3
id   category       phase1_of_3  plan_fix_of_3  guard_of_3
---  -------------  -----------  -------------  ----------
q02  official       1            0              0         
q03  official       0            1              2         
q04  official       1            3              3         
q05  official       2            3              3         
q06  official       0            0              2         
q09  official       0            0              0         
q10  official       0            2              3         
q11  single_table   0            3              3         
q20  group_topn     1            0              0         
q23  date_logic     3            0              3         
q24  date_logic     3            1              3         
q25  coded_value    2            3              3         
q28  returns        0            0              0         
q30  cross_channel  3            2              2         
```

## 10. Final agent by kind of question (three runs)

```
-- analysis/11_by_question_set.sql over final_r1, final_r2, final_r3
set       expected       runs  reached  wrong  needless_refusal  answered_unanswerable
--------  -------------  ----  -------  -----  ----------------  ---------------------
fresh     should answer  60    53       7      0                 0                    
fresh     should refuse  18    18       0      0                 0                    
official  should answer  30    22       7      1                 0                    
```

## 11. Tokens by step, Phase 1 and final

```
-- analysis/03_tokens_by_step.sql over phase1, final
batch   step         calls  input_tokens  output_tokens  of_which_reasoning  avg_input  avg_output  avg_latency_ms
------  -----------  -----  ------------  -------------  ------------------  ---------  ----------  --------------
final   write_sql    34     60511         17720          10974               1780.0     521.0       2388.0        
final   pick_tables  36     21727         7335           6305                604.0      204.0       1393.0        
phase1  write_sql    17     21820         5531           3899                1284.0     325.0       2250.0        
phase1  plan         35     20609         11700          9095                589.0      334.0       1906.0        
```

## 12. What the model was sent, by origin, Phase 1 and final

```
-- analysis/04_what_was_sent.sql over phase1, final
batch   origin     parts  characters  percent_of_all_sent  distinct_texts
------  ---------  -----  ----------  -------------------  --------------
final   catalog    70     156929      67.2                 26            
final   static     70     54756       23.5                 2             
final   user       70     13128       5.6                  36            
final   model      6      5513        2.4                  4             
final   validator  6      3152        1.4                  4             
phase1  catalog    52     73522       62.2                 15            
phase1  static     52     33942       28.7                 2             
phase1  user       52     7708        6.5                  35            
phase1  model      17     3008        2.5                  17            
```

## 13. Privacy scan of every request the shipped agent sent

```
python -m analysis.egress phase1 phase1_4keys phase1_one_worker fix_rate_limit final base_r1 base_r2 base_r3 plan_r1 plan_r2 plan_r3 final_r1 final_r2 final_r3
925 model requests scanned
CLEAN: no row or result value was sent
```

## 14. The scan on the experiment that sends stored values on purpose (it must find them)

```
python -m analysis.egress values_shown_r1
69 model requests scanned
852 findings: {'lakehouse text value': 807, "cell of this run's result": 19, 'number in catalog text that is not a catalog count': 26}
```

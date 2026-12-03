# Results

Written by `python -m analysis.report`. Every number comes from the run logs in `runs/`.

## 0. Facts about the data that shaped the design

```
store_sales: 288,464 rows; 21 of 23 columns have empty values, between 4.45% and 4.53% of rows each (keys such as ss_sold_date_sk included)
total store revenue from the sales table alone:      526778604.61
the same total after a join to the calendar table:   514226319.12
sales rows with no date, lost by that join:          12,926
rows where marital status = 'Married': 0   where it = 'M': 38,416   (no error either way)
item: 1,800 rows are records of 900 products (earlier records are kept)
calendar days whose quarter column differs from the quarter of their month: 450 (450 of them are the 1st of April, July or October)
the calendar's weekend flag is set on: Friday, Saturday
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
CLEAN: no row, stored value or result value was sent
```

## 14. The scan on the experiment that sends stored values on purpose (it must find them)

```
python -m analysis.egress values_shown_r1
69 model requests scanned
852 findings: {'lakehouse text value': 807, "cell of this run's result": 19, 'number in catalog text that is not a catalog count': 26}
```

## 15. Second question set, 40 questions written without sight of the agent: every version

```
-- analysis/20_set2_versions.sql over set2_phase1_r1, set2_phase1_r2, set2_phase1_r3, set2_final_r1, set2_final_r2, set2_final_r3, set2_errfix_r1, set2_errfix_r2, set2_errfix_r3, set2_guardfix_r1, set2_guardfix_r2, set2_guardfix_r3, set2_context_r1, set2_round2_r1, set2_round2_r2, set2_round2_r3, set2_ctxoff_r1, set2_ctxoff_r2, set2_ctxoff_r3
version                                        batches  runs  reached  wrong  needless_refusal  failed  model_calls_per_question  input_tokens_per_question  output_tokens_per_question
---------------------------------------------  -------  ----  -------  -----  ----------------  ------  ------------------------  -------------------------  --------------------------
1 phase 1                                      3        120   71       34     7                 8       2.04                      2748.0                     1255.0                    
2 round 1 final                                3        120   80       28     2                 10      2.32                      3500.0                     1242.0                    
3 + engine errors reach the model              3        120   78       35     1                 5       2.27                      3399.0                     1190.0                    
4 + guard keeps a value no row has             3        120   81       36     0                 3       2.2                       3282.0                     1162.0                    
5 + context layer, first version               1        40    31       7      2                 0       1.95                      3358.0                     1044.0                    
6 round 2, tuned on this set (shipped)         3        120   101      17     2                 0       1.93                      3603.0                     1096.0                    
7 the shipped code with the context layer off  3        120   84       32     1                 3       2.22                      3311.0                     1174.0                    
```

## 16. Second question set, question by question

```
-- analysis/21_set2_question_by_question.sql over set2_phase1_r1, set2_phase1_r2, set2_phase1_r3, set2_final_r1, set2_final_r2, set2_final_r3, set2_round2_r1, set2_round2_r2, set2_round2_r3, set2_ctxoff_r1, set2_ctxoff_r2, set2_ctxoff_r3
id   category           phase1_of_3  round1_of_3  round2_of_3  context_off_of_3
---  -----------------  -----------  -----------  -----------  ----------------
s01  official           3            2            2            3               
s02  official           0            3            2            0               
s03  official           3            3            2            3               
s04  official           2            2            3            3               
s05  official           0            0            3            0               
s06  official           3            3            2            2               
s07  official           0            3            3            1               
s08  official           0            0            2            3               
s09  official           0            0            0            0               
s10  official           3            1            3            1               
s11  official           0            0            2            3               
s12  official           3            3            2            3               
s14  official           0            0            0            0               
s17  grain              2            0            3            0               
s18  history_dimension  0            0            3            0               
s19  history_dimension  0            3            3            3               
s20  history_dimension  0            2            3            3               
s21  returns            1            1            1            0               
s22  returns            0            0            2            0               
s24  cross_channel      0            3            3            3               
s27  missing_keys       3            3            3            2               
s29  coded_value        0            0            3            0               
s30  coded_value        0            3            3            3               
s32  dates              0            0            0            0               
s35  absent_value       3            0            3            3               
```

## 17. The misses I read and named (analysis/failure_labels.csv)

```
set 1: round 1 final agent (final_r1 to r3): 15 misses read
   6  right numbers under a label the agent invented  (q20 q20 q20 q02 q02 q30)
   3  'by return date' read as a request for one row per date  (q28 q28 q28)
   3  question can be read two ways  (q09 q09 q09)
   1  quarter taken from month numbers not from the calendar's own quarter  (q02)
   1  the address on the sale used where the customer's current address was asked  (q03)
   1  a stored code or band the model could not spell  (q06)
set 2: round 1 final agent (set2_final_r1): 13 misses read
   3  a table that keeps earlier records read as one row per thing  (s18 s09 s17)
   2  my guard rejected a value that was right  (s35 s10)
   2  my error cleaner hid the engine's words from the model  (s08 s11)
   2  a stored code or band the model could not spell  (s05 s29)
   2  empty values counted or compared as if they were values  (s01 s14)
   1  rows multiplied by a join that identifies a row of neither table  (s22)
   1  'by return date' read as a request for one row per date  (s32)
```

## 18. The bug, one run line by line: my guard turned a right query into a wrong answer

```
runs/set2_final_r1/20261202-003513-647-s35.jsonl   verdict: wrong
line  1 question     How many store sales line items were rung up at our stores located in California?
line  6 plan         Join store_sales to store on ss_store_sk = s_store_sk, filter stores where s_state='CA', and count the matching rows as line items
line  7 query        SELECT COUNT(*) AS ca_line_item_count FROM store_sales ss JOIN store s ON ss.ss_store_sk = s.s_store_sk WHERE s.s_state = 'CA'
line 10 check FAILED text_values_exist_in_data: These text values are not in the data: store.s_state has no value 'CA' (the column holds 1 distinct values). You cannot see the stored values. Use a value written the way this column would store it, or use a different column.
line 12 plan         Join store_sales to store on ss_store_sk = s_store_sk and count all rows, since the single store row must be the California location; no explicit state filter is possible with the given data
line 13 query        SELECT COUNT(*) AS ca_line_item_count FROM store_sales ss JOIN store s ON ss.ss_store_sk = s.s_store_sk
line 20 final        answered: ca_line_item_count = 275460
```

## 18b. The same question after the fix

```
runs/set2_round2_r1/20261202-011506-711-s35.jsonl   verdict: correct
line  1 question     How many store sales line items were rung up at our stores located in California?
line  6 plan         Join store_sales to store on ss_store_sk = s_store_sk, filter stores where s_state='California', and count the resulting rows as line_item_count
line  7 query        SELECT COUNT(*) AS line_item_count FROM store_sales ss JOIN store s ON ss.ss_store_sk = s.s_store_sk WHERE s.s_state = 'California'
line 15 final        answered: line_item_count = 0
Note: 'California' was read as the stored value 'CA' (store.s_state).
Note: no row has store.s_state = 'CA'. Stored values: TN.
Left out: about 13,010 rows of store_sales (4.5%) have no ss_store_sk; they match nothing in store and are not in this answer.
```

## 19. A second fault: what the engine said and what the model was sent, before and after the fix

```
set2_final_r1 s05 line 24  engine said: Error during planning: Invalid function 'regexp_extract'. Did you mean 'regexp_match'?
set2_final_r1 s05 line 25  model was sent: Error during planning: Invalid function 'regexp_extract'. Did you mean '<hidden>'?
set2_final_r1 s08 line 8  engine said: Error during planning: Invalid function 'date_diff'. Did you mean 'date_bin'?
set2_final_r1 s08 line 9  model was sent: Error during planning: Invalid function 'date_diff'. Did you mean '<hidden>'?
set2_final_r1 s08 line 17  engine said: Error during planning: Invalid function 'datediff'. Did you mean 'date_bin'?
set2_final_r1 s08 line 18  model was sent: Error during planning: Invalid function 'datediff'. Did you mean '<hidden>'?
set2_final_r1 s08 line 23  engine said: Error during planning: Invalid function 'date_diff'. Did you mean 'date_bin'?
set2_final_r1 s08 line 24  model was sent: Error during planning: Invalid function 'date_diff'. Did you mean '<hidden>'?
set2_final_r1 s11 line 16  engine said: Error during planning: Invalid function 'datediff'. Did you mean 'date_bin'?
set2_final_r1 s11 line 17  model was sent: Error during planning: Invalid function '<hidden>'. Did you mean '<hidden>'?
set2_final_r1 s11 line 30  engine said: Error during planning: Invalid function 'date_diff'. Did you mean 'date_bin'?
set2_final_r1 s11 line 31  model was sent: Error during planning: Invalid function 'date_diff'. Did you mean '<hidden>'?
set2_final_r1: 7 queries rejected at planning; the model's copy of the error had words hidden in 6
set2_final_r1: 4 runs ended 'no query passed the checks': s05 s08 s11 s29
set2_round2_r1: 2 queries rejected at planning; the model's copy of the error had words hidden in 0
set2_round2_r1: 0 runs ended 'no query passed the checks':
```

## 20. What setup built: the context layer

```
context layer: 24 row keys, 107 relationships, 3 tables that keep earlier records, 33 arithmetic facts between number columns of 7 tables
  graded against the kit's declared keys: row keys 22 of 24, relationships 102 of 102, 5 found that the kit does not declare
  reviewed sentences kept: 24 tables, 89 columns, 5 notes (29 carry a check)
  row keys profiling got wrong (corrected by a reviewed entry): catalog_returns, inventory
  the 5 relationships found that the kit does not declare:
    customer.c_last_review_date_sk -> date_dim.d_date_sk
    web_page.wp_customer_sk -> customer.c_customer_sk
    catalog_returns.cr_item_sk + cr_order_number -> catalog_sales.cs_item_sk + cs_order_number
    store_returns.sr_item_sk + sr_ticket_number -> store_sales.ss_item_sk + ss_ticket_number
    web_returns.wr_item_sk + wr_order_number -> web_sales.ws_item_sk + ws_order_number
  columns the local code book covers: 29
```

## 21. The notes to the user, tried on the answers of every version before the context layer

```
397 answered runs in ['set2_phase1_r1', 'set2_phase1_r2', 'set2_phase1_r3', 'set2_final_r1', 'set2_final_r2', 'set2_final_r3', 'set2_errfix_r1', 'set2_errfix_r2', 'set2_errfix_r3', 'set2_guardfix_r1', 'set2_guardfix_r2', 'set2_guardfix_r3'], 133 of them wrong
  rows_left_out      on 309 answers, 110 of them wrong
  rows_multiplied    on   6 answers,  6 of them wrong
  value_no_row_has   on  11 answers,  4 of them wrong
  versions_counted   on  16 answers, 16 of them wrong
  wrong answers that carried a 'check this' or 'no row has' note: 26 of 133
```

## 21b. The same notes on the shipped agent's answers

```
106 answered runs in ['set2_round2_r1', 'set2_round2_r2', 'set2_round2_r3'], 17 of them wrong
  rows_left_out      on  82 answers, 15 of them wrong
  value_no_row_has   on   9 answers,  0 of them wrong
  wrong answers that carried a 'check this' or 'no row has' note: 0 of 17
```

## 22. The first 36 questions again: round 1 final and the shipped agent

```
-- analysis/22_set1_round2.sql over final_r1, final_r2, final_r3, set1_round2_r1, set1_round2_r2, set1_round2_r3
version              runs  reached  wrong  needless_refusal  failed  model_calls_per_question  input_tokens_per_question  output_tokens_per_question
-------------------  ----  -------  -----  ----------------  ------  ------------------------  -------------------------  --------------------------
1 round 1 final      108   93       14     1                 0       1.91                      2205.0                     645.0                     
2 round 2 (shipped)  108   94       9      5                 0       1.83                      2880.0                     660.0                     
```

## 23. Agents checking each other: a vote over three answers to the same question

```
40 questions, 3 runs each (set2_round2_r1, set2_round2_r2, set2_round2_r3)
  one answer per question:  101 of 120 runs, 33.7 of 40 on average
  vote over the 3 answers:  35 of 40, for 3 times the model calls
```

## 24. The renamed twin: same rows and questions, no name the benchmark uses

```
-- analysis/23_twin.sql over set2_ctxoff_r1, set2_ctxoff_r2, set2_ctxoff_r3, set2_twin_ctxoff_r1, set2_twin_ctxoff_r2, set2_twin_ctxoff_r3, set2_round2_r1, set2_round2_r2, set2_round2_r3, set2_twin_ctxon_r1, set2_twin_ctxon_r2, set2_twin_ctxon_r3
version                                     runs  reached  official_reached  official_runs  fresh_reached  fresh_runs  model_calls_per_question
------------------------------------------  ----  -------  ----------------  -------------  -------------  ----------  ------------------------
1 catalog only, the benchmark's own names   120   84       25                42             59             78          2.22                    
2 catalog only, renamed twin                120   64       16                42             48             78          2.15                    
3 context layer, the benchmark's own names  120   101      29                42             72             78          1.93                    
4 context layer, renamed twin               120   98       26                42             72             78          1.91                    
```

## 25. Privacy scan of every request the shipped agent sent in the second round

```
python -m analysis.egress set2_round2_r1 set2_round2_r2 set2_round2_r3 set1_round2_r1 set1_round2_r2 set1_round2_r3 sealed_round2_r1 sealed_round2_r2 sealed_round2_r3
608 model requests scanned
CLEAN: no row, stored value or result value was sent
```

## 26. The sealed set: 30 questions, run only after the shipped code was tagged

```
-- analysis/24_sealed.sql over sealed_phase1_r1, sealed_phase1_r2, sealed_phase1_r3, sealed_final_r1, sealed_final_r2, sealed_final_r3, sealed_ctxoff_r1, sealed_ctxoff_r2, sealed_ctxoff_r3, sealed_round2_r1, sealed_round2_r2, sealed_round2_r3
version                                        batches  runs  reached  wrong  needless_refusal  answered_unanswerable  failed  model_calls_per_question  input_tokens_per_question
---------------------------------------------  -------  ----  -------  -----  ----------------  ---------------------  ------  ------------------------  -------------------------
1 phase 1                                      3        90    51       34     1                 1                      3       2.01                      2524.0                   
2 round 1 final                                3        90    57       24     5                 0                      4       2.28                      3361.0                   
3 the shipped code with the context layer off  3        90    63       27     0                 0                      0       2.06                      2835.0                   
4 round 2 (shipped)                            3        90    72       15     3                 0                      0       1.98                      3474.0                   
```

## 27. A fault in my own tooling: two batches in one folder broke the spend ledger. These three batches were the first attempt at the sealed set

```
ledger_fault_r1: 30 runs, 15 ended on the broken ledger.  20261202-012512-706-z15.jsonl line 4: JSONDecodeError: Extra data: line 1 column 17 (char 16)
ledger_fault_r2: 30 runs, 30 ended on the broken ledger.  20261202-012724-172-z01.jsonl line 3: JSONDecodeError: Extra data: line 1 column 17 (char 16)
ledger_fault_r3: 30 runs, 28 ended on the broken ledger.  20261202-012735-466-z01.jsonl line 3: JSONDecodeError: Extra data: line 1 column 17 (char 16)
```

## 28. Sealed set, question by question: on how many of the 30 questions one version beats another

```
-- analysis/25_sealed_paired.sql over sealed_phase1_r1, sealed_phase1_r2, sealed_phase1_r3, sealed_final_r1, sealed_final_r2, sealed_final_r3, sealed_ctxoff_r1, sealed_ctxoff_r2, sealed_ctxoff_r3, sealed_round2_r1, sealed_round2_r2, sealed_round2_r3
comparison                                          questions_better  questions_worse  questions_same  runs_first  runs_second
--------------------------------------------------  ----------------  ---------------  --------------  ----------  -----------
1 shipped against the same code with the layer off  9                 5                16              72          63         
2 layer off (both fixes) against round 1            9                 5                16              63          57         
3 shipped against round 1                           10                4                16              72          57         
4 round 1 against phase 1                           10                4                16              57          51         
```

## 29. The notes to the user on answers they were not built from: the earlier versions on the sealed set

```
150 answered runs in ['sealed_phase1_r1', 'sealed_phase1_r2', 'sealed_phase1_r3', 'sealed_final_r1', 'sealed_final_r2', 'sealed_final_r3'], 58 of them wrong
  rows_left_out      on 107 answers, 44 of them wrong
  rows_multiplied    on   2 answers,  2 of them wrong
  versions_counted   on   4 answers,  4 of them wrong
  wrong answers that carried a 'check this' or 'no row has' note: 6 of 58
```

## 30. The code version each batch of the second round recorded

```
set2_round2_r1         800f999 (40 runs)
set2_round2_r2         800f999 (40 runs)
set2_round2_r3         800f999 (40 runs)
set2_ctxoff_r1         800f999 (40 runs)
set2_ctxoff_r2         800f999 (40 runs)
set2_ctxoff_r3         800f999 (40 runs)
set1_round2_r1         800f999 (36 runs)
set1_round2_r2         800f999 (36 runs)
set1_round2_r3         800f999 (36 runs)
sealed_round2_r1       e94f4df (30 runs)
sealed_round2_r2       e94f4df (30 runs)
sealed_round2_r3       e94f4df (30 runs)
sealed_ctxoff_r1       e94f4df (30 runs)
sealed_ctxoff_r2       e94f4df (30 runs)
sealed_ctxoff_r3       e94f4df (30 runs)
set2_twin_ctxoff_r1    c2ed6e6 (40 runs)
set2_twin_ctxoff_r2    e94f4df (40 runs)
set2_twin_ctxoff_r3    e94f4df (40 runs)
set2_twin_ctxon_r1     c2ed6e6+dirty (40 runs)
set2_twin_ctxon_r2     e94f4df (40 runs)
set2_twin_ctxon_r3     e94f4df (40 runs)
ledger_fault_r1        8f24c2c (30 runs)
ledger_fault_r2        8f24c2c (30 runs)
ledger_fault_r3        8f24c2c (30 runs)
```

## 31. Every run of the final code replayed with today's code (recorded model replies, real queries). The 318 runs of the second round were replayed the same way at tag `shipped`; the prompts have changed since

```
415 runs of 16 batches replayed: {'same': 415}
```

## 32. A third question set by a second writer (24 questions, a different assistant model, no sight of the agent or of the other sets): runs that reached the outcome

```
1 phase 1                                 52 of 72   per run: [15, 19, 18]   wrong: 17   needless refusals: 2   failed: 1
2 round 1 final                           53 of 72   per run: [19, 17, 17]   wrong: 13   needless refusals: 3   failed: 3
3 the shipped code, context layer off     55 of 72   per run: [18, 18, 19]   wrong: 13   needless refusals: 3   failed: 1
4 round 2 (shipped)                       63 of 72   per run: [21, 21, 21]   wrong: 6   needless refusals: 3   failed: 0
```

## 33. Third round. Needless refusals of every version, and the step at which each was made. Step 1 picks tables and has seen no column

```
questions         version                                  runs  needless refusals  of them at step 1  right refusals
first 36          round 1 final (no context layer)          108                  1                  0              18
first 36          round 2 shipped, 2 Dec                    108                  5                  5              18
the 40            round 1 final (no context layer)          120                  2                  0              12
the 40            catalog only (context layer off)          120                  1                  0              12
the 40            round 2 shipped, 2 Dec                    120                  2                  2              12
the 40            round 2 shipped, run again 3 Dec          120                  2                  2              12
held back 30      round 1 final (no context layer)           90                  5                  0               9
held back 30      catalog only (context layer off)           90                  0                  0               9
held back 30      round 2 shipped, 2 Dec                     90                  3                  3               9
held back 30      round 2 shipped, run again 3 Dec           90                  2                  2               9
second writer 24  round 1 final (no context layer)           72                  3                  0              12
second writer 24  catalog only (context layer off)           72                  3                  0              12
second writer 24  round 2 shipped, 2 Dec                     72                  3                  3              12
second writer 24  round 2 shipped, run again 3 Dec           72                  1                  1              12
```

## 34. The bug, one run line by line: a true sentence about a table was read as a complete one

```
runs/set1_round2_r1/20261202-011636-736-q07.jsonl   verdict: needless_refusal
line  1 question     In November 1999, list every brand of items whose manager is number 28 with its total store extended sales price, ranked from highest to lowest total. Show the brand ID, brand name and total.
line  3 plan         No table in the list contains a manager identifier (e.g., manager number 28), so the request cannot be satisfied.
line  4 final        refused: Cannot answer: No table in the list contains a manager identifier (e.g., manager number 28), so the request cannot be satisfied.
```

## 34b. The same question before the context layer existed

```
runs/final_r1/20261201-213117-883-q07.jsonl   verdict: correct
line  1 question     In November 1999, list every brand of items whose manager is number 28 with its total store extended sales price, ranked from highest to lowest total. Show the brand ID, brand name and total.
line  6 plan         Join store_sales to item on item key and to date_dim on sold date; filter manager_id=28 and date year=1999 month=11; group by brand id and name and sum ss_ext_sales_price; order by total descending
line  7 query        SELECT i.i_brand_id AS brand_id, i.i_brand AS brand_name, SUM(ss.ss_ext_sales_price) AS total_sales FROM store_sales ss JOIN item i ON ss.ss_item_sk = i.i_item_sk JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk WHERE i.i_manag
line 14 final        answered: brand_id | brand_name | total_sales
3003001 | exportiexporti #1 | 46415.72
1001002 | amalgamalg #2 | 40187.42
1001001 | amalgamalg #1 | 35403.78
4001001 | amalgedu pack #1 | 35040.52
2001001 | amalgimporto #1 | 34463.78
9016003 | corpunivamalg #3 | 33905.91
6015001 | scholarbrand #1 | 33877.53
80060
```

## 34c. After the fix: a run that refused at step 1, was shown every column name, and then answered

```
runs/set1_r3_r1/20261203-022815-055-q07.jsonl   verdict: correct
line  1 question     In November 1999, list every brand of items whose manager is number 28 with its total store extended sales price, ranked from highest to lowest total. Show the brand ID, brand name and total.
line  3 check FAILED refusal_made_with_every_column_in_view: No table includes a manager identifier; the available schema lacks any column linking items or brands to a manager number such as 28.
line  9 plan         Join store_sales to item on ss_item_sk, filter items with i_manager_id=28, join to date_dim on ss_sold_date_sk, filter d_year=1999 and d_moy=11, group by i_brand_id and i_brand, sum ss_ext_sales_price, order by total descending
line 10 query        SELECT i.i_brand_id AS brand_id, i.i_brand AS brand_name, SUM(ss.ss_ext_sales_price) AS total_sales FROM store_sales ss JOIN item i ON ss.ss_item_sk = i.i_item_sk JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk WHERE i.i_manag
line 18 final        answered: brand_id | brand_name | total_sales
3003001 | exportiexporti #1 | 46415.72
1001002 | amalgamalg #2 | 40187.42
1001001 | amalgamalg #1 | 35403.78
4001001 | amalgedu pack #1 | 35040.52
2001001 | amalgimporto #1 | 34463.78
9016003 | corpunivamalg #3 | 33905.91
6015001 | scholarbrand #1 | 33877.53
80060
```

## 35. Every question set, three runs each: before the context layer, the shipped agent, the shipped code run again on 3 Dec, and the first version of the fix

```
questions         version                                                reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q
first 36          round 1 final (no context layer)                        93/108  [30, 32, 31]     14         1       0     1.91         2204    645
first 36          round 2 shipped, 2 Dec                                  94/108  [32, 31, 31]      9         5       0     1.83         2880    660
first 36          round 3, first version of the fix                       97/108  [32, 33, 32]      9         0       0     2.11         3966    815
the 40            catalog only (context layer off)                        84/120  [28, 30, 26]     32         1       3     2.22         3311   1174
the 40            round 2 shipped, 2 Dec                                 101/120  [33, 35, 33]     17         2       0     1.93         3603   1096
the 40            round 2 shipped, run again 3 Dec                       100/120  [34, 34, 32]     18         2       0     1.92         3629   1148
the 40            round 3, first version of the fix                      107/120  [36, 36, 35]     10         0       0     2.07         4124   1275
held back 30      catalog only (context layer off)                        63/ 90  [22, 20, 21]     27         0       0     2.06         2835   1015
held back 30      round 2 shipped, 2 Dec                                  72/ 90  [23, 25, 24]     15         3       0     1.98         3474   1051
held back 30      round 2 shipped, run again 3 Dec                        74/ 90  [24, 25, 25]     14         2       0     2.00         3544   1090
held back 30      round 3, first version of the fix                       76/ 90  [27, 25, 24]     13         0       0     2.12         3950   1159
second writer 24  catalog only (context layer off)                        55/ 72  [18, 18, 19]     13         3       1     1.99         2418    773
second writer 24  round 2 shipped, 2 Dec                                  63/ 72  [21, 21, 21]      6         3       0     1.79         2831    713
second writer 24  round 2 shipped, run again 3 Dec                        63/ 72  [21, 21, 21]      8         1       0     1.83         3126    770
second writer 24  round 3, first version of the fix                       62/ 72  [21, 20, 21]     10         0       0     2.04         3637    831
```

## 35b. Question by question: on how many questions the first version of the fix is right in more runs, in fewer, in as many

```
first 36          round 3, first version of the fix  against  round 2 shipped, 2 Dec: better on 2 questions, worse on 1, same on 33
the 40            round 3, first version of the fix  against  round 2 shipped, 2 Dec: better on 9 questions, worse on 2, same on 29
the 40            round 3, first version of the fix  against  round 2 shipped, run again 3 Dec: better on 6 questions, worse on 1, same on 33
held back 30      round 3, first version of the fix  against  round 2 shipped, 2 Dec: better on 5 questions, worse on 3, same on 22
held back 30      round 3, first version of the fix  against  round 2 shipped, run again 3 Dec: better on 4 questions, worse on 3, same on 23
second writer 24  round 3, first version of the fix  against  round 2 shipped, 2 Dec: better on 0 questions, worse on 1, same on 23
second writer 24  round 3, first version of the fix  against  round 2 shipped, run again 3 Dec: better on 0 questions, worse on 1, same on 23
```

## 36. What the new check did in every run that refused at step 1, and the refusals that were left

```
first 36          round 3, first version of the fix        refused at step 1 in 23 runs; after seeing every column name: 2 answered_unanswerable, 5 correct, 16 correct_refusal
the 40            round 3, first version of the fix        refused at step 1 in 11 runs; after seeing every column name: 2 correct, 9 correct_refusal
held back 30      round 3, first version of the fix        refused at step 1 in 10 runs; after seeing every column name: 1 answered_unanswerable, 2 correct, 7 correct_refusal
second writer 24  round 3, first version of the fix        refused at step 1 in 14 runs; after seeing every column name: 12 correct_refusal, 2 wrong
questions         version                                  runs  needless refusals  of them at step 1  right refusals
first 36          round 3, first version of the fix         108                  0                  0              16
the 40            round 3, first version of the fix         120                  0                  0               9
held back 30      round 3, first version of the fix          90                  0                  0               8
second writer 24  round 3, first version of the fix          72                  0                  0              12
```

## 36b. The price of the first version: a question the lakehouse cannot answer, refused, then answered

```
runs/set1_r3_r1/20261203-022828-985-q31.jsonl   verdict: answered_unanswerable
line  1 question     How many people visited our website in 2001, and what share of those visitors went on to buy something?
line  3 check FAILED refusal_made_with_every_column_in_view: No table containing website visit or traffic data (e.g., page views or visitor logs) is present, so the number of visitors cannot be determined.
line  9 plan         Join web_page to date_dim on wp_access_date_sk to filter rows from 2001, then count distinct wp_customer_sk as total visitors; intersect those customers with web_sales.ws_bill_customer_sk to count how many also made a purchase, an
line 10 query        WITH visitors AS ( SELECT DISTINCT wp.wp_customer_sk FROM web_page wp JOIN date_dim d ON wp.wp_access_date_sk = d.d_date_sk WHERE d.d_year = 2001 AND wp.wp_customer_sk IS NOT NULL ), buyers AS ( SELECT DISTINCT ws.ws_bill_customer
line 18 final        answered: total_visitors | purchase_share
0 | 
(1 rows)
```

## 36c. The same price without the check: a hint I had added to the table prompt (three runs of one question)

```
runs/set2_r3_r1/20261203-022633-786-s39.jsonl   verdict: answered_unanswerable
line  1 question     How many days, on average, did it take web orders to reach the customer's door after they were shipped in 2002?
line  6 plan         Join web_sales to date_dim on ws_ship_date_sk to filter rows where the ship year is 2002, then compute the difference between ship and sold date keys (days) and take the average
line  7 query        SELECT AVG(ws_ship_date_sk - ws_sold_date_sk) AS avg_days FROM web_sales ws JOIN date_dim d ON ws.ws_ship_date_sk = d.d_date_sk WHERE d.d_year = 2002
line 15 final        answered: avg_days = 60.21597083
Not in this answer, because their join key is empty: about 21 rows of web_sales with no ws_ship_date_sk (0.0%).
```

## 37. The check reworded and the hint removed: the 19 questions the change can touch, three passes on the free tier

```
questions         version                                                reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q
first 36          round 3, check reworded: the 8 questions it can touch   24/ 24  [8, 8, 8]         0         0       0     2.25         4792    620
the 40            round 3, check reworded: the 6 questions it can touch   18/ 18  [6, 6, 6]         0         0       0     2.11         4732   1034
second writer 24  round 3, check reworded: the 5 questions it can touch   12/ 15  [4, 4, 4]         3         0       0     2.07         4234    541
first 36          round 3, check reworded: the 8 questions it can touch refused at step 1 in 24 runs; after seeing every column name: 6 correct, 18 correct_refusal
the 40            round 3, check reworded: the 6 questions it can touch refused at step 1 in 14 runs; after seeing every column name: 2 correct, 12 correct_refusal
second writer 24  round 3, check reworded: the 5 questions it can touch refused at step 1 in 13 runs; after seeing every column name: 12 correct_refusal, 1 wrong
questions         version                                  runs  needless refusals  of them at step 1  right refusals
first 36          round 3, check reworded: the 8 questions it can touch   24                  0                  0              18
the 40            round 3, check reworded: the 6 questions it can touch   18                  0                  0              12
second writer 24  round 3, check reworded: the 5 questions it can touch   15                  0                  0              12
```

## 37a. One more word changed after the privacy scan flagged it (section 43): the same 19 questions on the final wording, one pass

```
questions         version                                                reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q
first 36          round 3, final wording: the same 8 questions             8/  8  [8]               0         0       0     2.25         4792    616
the 40            round 3, final wording: the same 6 questions             6/  6  [6]               0         0       0     2.17         4910    998
second writer 24  round 3, final wording: the same 5 questions             4/  5  [4]               1         0       0     2.00         3999    509
first 36          round 3, final wording: the same 8 questions refused at step 1 in 8 runs; after seeing every column name: 2 correct, 6 correct_refusal
the 40            round 3, final wording: the same 6 questions refused at step 1 in 5 runs; after seeing every column name: 1 correct, 4 correct_refusal
second writer 24  round 3, final wording: the same 5 questions refused at step 1 in 4 runs; after seeing every column name: 4 correct_refusal
questions         version                                  runs  needless refusals  of them at step 1  right refusals
first 36          round 3, final wording: the same 8 questions    8                  0                  0               6
the 40            round 3, final wording: the same 6 questions    6                  0                  0               4
second writer 24  round 3, final wording: the same 5 questions    5                  0                  0               4
```

## 37b. The final code on every question set, three runs each (present only if it was measured)

```
questions         version                                                reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q
first 36          round 3, final code                                    101/108  [34, 34, 33]      6         0       0     2.08         3732    774
the 40            round 3, final code                                    110/120  [36, 37, 37]     10         0       0     2.10         4120   1229
held back 30      round 3, final code                                     72/ 90  [24, 24, 24]     18         0       0     2.19         4158   1143
second writer 24  round 3, final code                                     61/ 72  [21, 21, 19]     11         0       0     2.04         3564    784
questions         version                                  runs  needless refusals  of them at step 1  right refusals
first 36          round 3, final code                       108                  0                  0              17
the 40            round 3, final code                       120                  0                  0              12
held back 30      round 3, final code                        90                  0                  0               9
second writer 24  round 3, final code                        72                  0                  0              12
```

## 38. How much of the context layer needs an author: catalog only, profiling only (every sentence, note and the code book removed), and the shipped layer

```
questions         version                                                reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q
first 36          round 1 final (no context layer)                        93/108  [30, 32, 31]     14         1       0     1.91         2204    645
first 36          profiling only, nothing a person wrote                  96/108  [32, 32, 32]     12         0       0     1.87         1945    712
first 36          round 2 shipped, 2 Dec                                  94/108  [32, 31, 31]      9         5       0     1.83         2880    660
the 40            catalog only (context layer off)                        84/120  [28, 30, 26]     32         1       3     2.22         3311   1174
the 40            profiling only, nothing a person wrote                  90/120  [29, 29, 32]     29         0       1     2.16         2897   1272
the 40            round 2 shipped, run again 3 Dec                       100/120  [34, 34, 32]     18         2       0     1.92         3629   1148
held back 30      catalog only (context layer off)                        63/ 90  [22, 20, 21]     27         0       0     2.06         2835   1015
held back 30      profiling only, nothing a person wrote                  67/ 90  [23, 22, 22]     21         0       0     2.03         2488   1083
held back 30      round 2 shipped, run again 3 Dec                        74/ 90  [24, 25, 25]     14         2       0     2.00         3544   1090
second writer 24  catalog only (context layer off)                        55/ 72  [18, 18, 19]     13         3       1     1.99         2418    773
second writer 24  profiling only, nothing a person wrote                  60/ 72  [20, 20, 20]     12         0       0     1.89         2012    775
second writer 24  round 2 shipped, run again 3 Dec                        63/ 72  [21, 21, 21]      8         1       0     1.83         3126    770
```

## 39. Accepted queries from the agent's own logs sent as examples: measured, not shipped

```
questions         version                                                reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q
the 40            round 2 shipped, run again 3 Dec                       100/120  [34, 34, 32]     18         2       0     1.92         3629   1148
the 40            round 2 + accepted queries as examples                  95/120  [31, 31, 33]     22         3       0     1.91         4079   1156
the 40            profiling only, nothing a person wrote                  90/120  [29, 29, 32]     29         0       1     2.16         2897   1272
the 40            profiling only + its own accepted queries as examples   93/120  [29, 32, 32]     24         0       3     2.17         3703   1321
held back 30      round 2 shipped, run again 3 Dec                        74/ 90  [24, 25, 25]     14         2       0     2.00         3544   1090
held back 30      round 2 + accepted queries as examples                  74/ 90  [26, 25, 23]     14         2       0     1.94         4002   1039
held back 30      profiling only, nothing a person wrote                  67/ 90  [23, 22, 22]     21         0       0     2.03         2488   1083
held back 30      profiling only + its own accepted queries as examples   65/ 90  [22, 23, 20]     24         0       1     2.03         3261   1186
second writer 24  round 2 shipped, run again 3 Dec                        63/ 72  [21, 21, 21]      8         1       0     1.83         3126    770
second writer 24  round 2 + accepted queries as examples                  60/ 72  [20, 20, 20]     10         2       0     1.90         3721    822
second writer 24  profiling only, nothing a person wrote                  60/ 72  [20, 20, 20]     12         0       0     1.89         2012    775
second writer 24  profiling only + its own accepted queries as examples   62/ 72  [20, 21, 21]     10         0       0     1.90         2593    782
```

## 40. A vote over three answers to one question, compared by value: the batches of 2 Dec, the same code on 3 Dec, and the first version of the fix

```
the 40            round 2 shipped, 2 Dec                   one answer:  33.7 of 40   vote of 3: 36 of 40   all agree on 30 questions (27 right)   not all agree on 10 (9 right by vote)
the 40            round 2 shipped, run again 3 Dec         one answer:  33.3 of 40   vote of 3: 33 of 40   all agree on 32 questions (30 right)   not all agree on 8 (3 right by vote)
the 40            round 3, first version of the fix        one answer:  35.7 of 40   vote of 3: 36 of 40   all agree on 38 questions (34 right)   not all agree on 2 (2 right by vote)
held back 30      round 2 shipped, 2 Dec                   one answer:  24.0 of 30   vote of 3: 26 of 30   all agree on 23 questions (19 right)   not all agree on 7 (7 right by vote)
held back 30      round 2 shipped, run again 3 Dec         one answer:  24.7 of 30   vote of 3: 25 of 30   all agree on 24 questions (22 right)   not all agree on 6 (3 right by vote)
held back 30      round 3, first version of the fix        one answer:  25.3 of 30   vote of 3: 25 of 30   all agree on 26 questions (24 right)   not all agree on 4 (1 right by vote)
second writer 24  round 2 shipped, 2 Dec                   one answer:  21.0 of 24   vote of 3: 21 of 24   all agree on 24 questions (21 right)   not all agree on 0 (0 right by vote)
second writer 24  round 2 shipped, run again 3 Dec         one answer:  21.0 of 24   vote of 3: 21 of 24   all agree on 23 questions (21 right)   not all agree on 1 (0 right by vote)
second writer 24  round 3, first version of the fix        one answer:  20.7 of 24   vote of 3: 21 of 24   all agree on 23 questions (20 right)   not all agree on 1 (1 right by vote)
```

## 40b. The same vote over three differently informed answers (layer on, layer off, with examples)

```
set2_ctl_r1 + set2_ctxoff_r1 + set2_mem_r1           the first alone: 34 of 40   vote of the three: 33 of 40
set2_ctl_r2 + set2_ctxoff_r2 + set2_mem_r2           the first alone: 34 of 40   vote of the three: 35 of 40
set2_ctl_r3 + set2_ctxoff_r3 + set2_mem_r3           the first alone: 32 of 40   vote of the three: 32 of 40
sealed_ctl_r1 + sealed_ctxoff_r1 + sealed_mem_r1     the first alone: 24 of 30   vote of the three: 27 of 30
sealed_ctl_r2 + sealed_ctxoff_r2 + sealed_mem_r2     the first alone: 25 of 30   vote of the three: 25 of 30
sealed_ctl_r3 + sealed_ctxoff_r3 + sealed_mem_r3     the first alone: 25 of 30   vote of the three: 25 of 30
writer2_ctl_r1 + writer2_ctxoff_r1 + writer2_mem_r1  the first alone: 21 of 24   vote of the three: 21 of 24
writer2_ctl_r2 + writer2_ctxoff_r2 + writer2_mem_r2  the first alone: 21 of 24   vote of the three: 20 of 24
writer2_ctl_r3 + writer2_ctxoff_r3 + writer2_mem_r3  the first alone: 21 of 24   vote of the three: 21 of 24
```

## 41. What profiling found on its own: arithmetic between number columns, next to the sentences I had written by hand

```
33 facts in 7 tables, each true on every row where its columns are filled:
  catalog_returns
    cr_return_amt_inc_tax = cr_return_amount + cr_return_tax   (13,915 rows)
  catalog_sales
    cs_ext_sales_price = cs_quantity * cs_sales_price   (142,372 rows)
    cs_ext_sales_price = cs_coupon_amt + cs_net_paid   (142,338 rows)
    cs_ext_wholesale_cost = cs_quantity * cs_wholesale_cost   (142,367 rows)
    cs_ext_list_price = cs_quantity * cs_list_price   (142,384 rows)
    cs_ext_list_price = cs_ext_discount_amt + cs_ext_sales_price   (142,363 rows)
    cs_net_paid = cs_ext_wholesale_cost + cs_net_profit   (142,533 rows)
    cs_net_paid_inc_tax = cs_ext_tax + cs_net_paid   (142,377 rows)
    cs_net_paid_inc_ship = cs_ext_ship_cost + cs_net_paid   (142,525 rows)
    cs_net_paid_inc_ship_tax = cs_ext_ship_cost + cs_net_paid_inc_tax   (142,531 rows)
    cs_net_paid_inc_ship_tax = cs_ext_tax + cs_net_paid_inc_ship   (142,941 rows)
  date_dim
    d_week_seq = d_fy_week_seq   (73,049 rows)
    d_quarter_seq = d_fy_quarter_seq   (73,049 rows)
    d_year = d_fy_year   (73,049 rows)
  store_returns
    sr_return_amt_inc_tax = sr_return_amt + sr_return_tax   (26,959 rows)
  store_sales
    ss_ext_discount_amt = ss_coupon_amt   (275,487 rows)
    ss_ext_sales_price = ss_quantity * ss_sales_price   (265,836 rows)
    ss_ext_sales_price = ss_coupon_amt + ss_net_paid   (265,860 rows)
    ss_ext_wholesale_cost = ss_quantity * ss_wholesale_cost   (265,859 rows)
    ss_ext_list_price = ss_quantity * ss_list_price   (265,766 rows)
    ss_net_paid = ss_ext_wholesale_cost + ss_net_profit   (265,837 rows)
    ss_net_paid_inc_tax = ss_ext_tax + ss_net_paid   (265,882 rows)
  web_returns
    wr_return_amt_inc_tax = wr_return_amt + wr_return_tax   (6,452 rows)
  web_sales
    ws_ext_sales_price = ws_quantity * ws_sales_price   (71,594 rows)
    ws_ext_sales_price = ws_coupon_amt + ws_net_paid   (71,599 rows)
    ws_ext_wholesale_cost = ws_quantity * ws_wholesale_cost   (71,598 rows)
    ws_ext_list_price = ws_quantity * ws_list_price   (71,599 rows)
    ws_ext_list_price = ws_ext_discount_amt + ws_ext_sales_price   (71,598 rows)
    ws_net_paid = ws_ext_wholesale_cost + ws_net_profit   (71,603 rows)
    ws_net_paid_inc_tax = ws_ext_tax + ws_net_paid   (71,597 rows)
    ws_net_paid_inc_ship = ws_ext_ship_cost + ws_net_paid   (71,604 rows)
    ws_net_paid_inc_ship_tax = ws_ext_ship_cost + ws_net_paid_inc_tax   (71,606 rows)
    ws_net_paid_inc_ship_tax = ws_ext_tax + ws_net_paid_inc_ship   (71,613 rows)
the arithmetic sentences of the second round, each looked up as a formula:
    found in 3 of 3 tables   quantity x price charged per unit
    found in 3 of 3 tables   quantity x list price per unit
    found in 3 of 3 tables   quantity x our cost per unit
    found in 2 of 2 tables   discount = list value minus charged value
    found in 1 of 1 tables   discount = same amount as the coupon
    found in 3 of 3 tables   net paid = charged value minus coupon
    found in 3 of 3 tables   net paid plus tax
    found in 2 of 2 tables   net paid plus shipping
    found in 2 of 2 tables   net paid plus shipping plus tax
    found in 1 of 1 tables   net profit = net paid minus our cost of the units
    found in 3 of 3 tables   refunded value plus tax
sentences found as a formula in every table they are about: 11 of 11
```

## 42. The same questions again: answered with the accepted query and no model call

```
set2_repeat_r1: 40 questions
  answered with the accepted query, no model call: 33, of them right 33; model calls 0, tokens 0, median time 90 ms
  answered the long way (no accepted query for them): 7, of them right 4; model calls 14, tokens 37919
```

## 43. Privacy scan of every request the agent sent in the third round, by version. The first two wordings of the new check held the word 'tables', which is a stored value in this data

```
the 40            round 2 shipped, run again 3 Dec                        230 requests: clean
held back 30      round 2 shipped, run again 3 Dec                        180 requests: clean
second writer 24  round 2 shipped, run again 3 Dec                        132 requests: clean
first 36          profiling only, nothing a person wrote                  202 requests: clean
the 40            profiling only, nothing a person wrote                  259 requests: clean
held back 30      profiling only, nothing a person wrote                  183 requests: clean
second writer 24  profiling only, nothing a person wrote                  136 requests: clean
first 36          round 3, first version of the fix                       228 requests: 15 findings
                                                                                15 x lakehouse text value: 'tables'
the 40            round 3, first version of the fix                       248 requests: 7 findings
                                                                                 7 x lakehouse text value: 'tables'
held back 30      round 3, first version of the fix                       191 requests: 9 findings
                                                                                 9 x lakehouse text value: 'tables'
second writer 24  round 3, first version of the fix                       147 requests: 11 findings
                                                                                11 x lakehouse text value: 'tables'
first 36          round 3, check reworded: the 8 questions it can touch    54 requests: 19 findings
                                                                                19 x lakehouse text value: 'tables'
the 40            round 3, check reworded: the 6 questions it can touch    38 requests: 8 findings
                                                                                 8 x lakehouse text value: 'tables'
second writer 24  round 3, check reworded: the 5 questions it can touch    31 requests: 12 findings
                                                                                12 x lakehouse text value: 'tables'
first 36          round 3, final wording: the same 8 questions             18 requests: clean
the 40            round 3, final wording: the same 6 questions             13 requests: clean
second writer 24  round 3, final wording: the same 5 questions             10 requests: clean
first 36          round 3, final code                                     225 requests: clean
the 40            round 3, final code                                     252 requests: clean
held back 30      round 3, final code                                     197 requests: clean
second writer 24  round 3, final code                                     147 requests: clean
the 40            round 3, the 40 asked again (memory may reuse)           14 requests: 3 findings
                                                                                 3 x lakehouse text value: 'tables'
first 36          round 3, final code: 6 questions, 3 workers, one free key   12 requests: clean
```

## 43b. The same scan on the examples experiment (not shipped): words of my own header that are stored values, and years inside names the model had made up

```
the 40            round 2 + accepted queries as examples                  229 requests: 259 findings
                                                                               109 x lakehouse text value: 'tables'
                                                                                79 x lakehouse text value: 'Each'
                                                                                34 x number in memory text: '2002'
                                                                                31 x number in memory text: '2001'
held back 30      round 2 + accepted queries as examples                  175 requests: 197 findings
                                                                                85 x lakehouse text value: 'tables'
                                                                                75 x lakehouse text value: 'Each'
                                                                                25 x number in memory text: '2001'
                                                                                 9 x number in memory text: '2002'
second writer 24  round 2 + accepted queries as examples                  137 requests: 147 findings
                                                                                65 x lakehouse text value: 'tables'
                                                                                44 x lakehouse text value: 'Each'
                                                                                22 x number in memory text: '2001'
                                                                                16 x number in memory text: '2002'
the 40            profiling only + its own accepted queries as examples   261 requests: 123 findings
                                                                                63 x number in memory text: '2001'
                                                                                60 x number in memory text: '2002'
held back 30      profiling only + its own accepted queries as examples   183 requests: 123 findings
                                                                                66 x number in memory text: '2001'
                                                                                57 x number in memory text: '2002'
second writer 24  profiling only + its own accepted queries as examples   137 requests: 27 findings
                                                                                17 x number in memory text: '2001'
                                                                                10 x number in memory text: '2002'
```

## 44. The code version each batch of the third round recorded

```
set2_ctl_r1            cc4342e (40 runs)
set2_ctl_r2            cc4342e (40 runs)
set2_ctl_r3            cc4342e (40 runs)
sealed_ctl_r1          cc4342e (30 runs)
sealed_ctl_r2          cc4342e (30 runs)
sealed_ctl_r3          cc4342e (30 runs)
writer2_ctl_r1         cc4342e (24 runs)
writer2_ctl_r2         cc4342e (24 runs)
writer2_ctl_r3         cc4342e (24 runs)
set2_mem_r1            cc4342e (40 runs)
set2_mem_r2            cc4342e (40 runs)
set2_mem_r3            cc4342e (40 runs)
sealed_mem_r1          cc4342e (30 runs)
sealed_mem_r2          cc4342e (30 runs)
sealed_mem_r3          cc4342e (30 runs)
writer2_mem_r1         cc4342e (24 runs)
writer2_mem_r2         cc4342e (24 runs)
writer2_mem_r3         cc4342e (24 runs)
set1_prof_r1           0f0c1d6 (36 runs)
set1_prof_r2           0f0c1d6 (36 runs)
set1_prof_r3           0f0c1d6 (36 runs)
set2_prof_r1           0f0c1d6 (40 runs)
set2_prof_r2           0f0c1d6 (40 runs)
set2_prof_r3           0f0c1d6 (40 runs)
sealed_prof_r1         0f0c1d6 (30 runs)
sealed_prof_r2         0f0c1d6 (30 runs)
sealed_prof_r3         0f0c1d6 (30 runs)
writer2_prof_r1        0f0c1d6 (24 runs)
writer2_prof_r2        0f0c1d6 (24 runs)
writer2_prof_r3        0f0c1d6 (24 runs)
set2_profmem_r1        0f0c1d6 (40 runs)
set2_profmem_r2        0f0c1d6 (40 runs)
set2_profmem_r3        0f0c1d6 (40 runs)
sealed_profmem_r1      0f0c1d6 (30 runs)
sealed_profmem_r2      0f0c1d6 (30 runs)
sealed_profmem_r3      0f0c1d6 (30 runs)
writer2_profmem_r1     0f0c1d6 (24 runs)
writer2_profmem_r2     0f0c1d6 (24 runs)
writer2_profmem_r3     0f0c1d6 (24 runs)
set1_r3_r1             df4aa04 (36 runs)
set1_r3_r2             df4aa04 (36 runs)
set1_r3_r3             df4aa04 (36 runs)
set2_r3_r1             df4aa04 (40 runs)
set2_r3_r2             df4aa04 (40 runs)
set2_r3_r3             df4aa04 (40 runs)
sealed_r3_r1           df4aa04 (30 runs)
sealed_r3_r2           df4aa04 (30 runs)
sealed_r3_r3           df4aa04 (30 runs)
writer2_r3_r1          df4aa04 (24 runs)
writer2_r3_r2          df4aa04 (24 runs)
writer2_r3_r3          df4aa04 (24 runs)
set1_gate_r1           d9d9682 (8 runs)
set1_gate_r2           d9d9682 (8 runs)
set1_gate_r3           d9d9682 (8 runs)
set2_gate_r1           d9d9682 (6 runs)
set2_gate_r2           d9d9682 (6 runs)
set2_gate_r3           d9d9682 (6 runs)
writer2_gate_r1        d9d9682 (5 runs)
writer2_gate_r2        d9d9682 (5 runs)
writer2_gate_r3        d9d9682 (5 runs)
set1_check_r1          66f85e7 (8 runs)
set2_check_r1          66f85e7 (6 runs)
writer2_check_r1       66f85e7 (5 runs)
set1_final3_r1         0ff8423 (36 runs)
set1_final3_r2         0ff8423 (36 runs)
set1_final3_r3         0ff8423 (36 runs)
set2_final3_r1         0ff8423 (40 runs)
set2_final3_r2         0ff8423 (40 runs)
set2_final3_r3         0ff8423 (40 runs)
sealed_final3_r1       0ff8423 (30 runs)
sealed_final3_r2       0ff8423 (30 runs)
sealed_final3_r3       0ff8423 (30 runs)
writer2_final3_r1      0ff8423 (24 runs)
writer2_final3_r2      0ff8423 (24 runs)
writer2_final3_r3      0ff8423 (24 runs)
set2_repeat_r1         931602d (40 runs)
set1_line_r1           7fc1712 (6 runs)
```

## 45. The token budget on one free key with two or three workers: before requests were let in in the order they arrived (the one-pass check) and after (six questions, final code)

```
set2_check_r1 (code 66f85e7): 6 runs, 19 waits for room in the budget, 0 of them in line behind an earlier request
  longest single wait: 37 s for a request of 4989 tokens at step pick_tables
  the run that waited longest in total: s12, 243 s
set1_line_r1 (code 7fc1712): 6 runs, 19 waits for room in the budget, 9 of them in line behind an earlier request
  longest single wait: 57 s for a request of 4903 tokens at step pick_tables
  the run that waited longest in total: q36, 109 s
```

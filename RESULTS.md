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
context layer: 24 row keys, 107 relationships, 3 tables that keep earlier records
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

## 31. Every measured run of the shipped agent replayed with today's code (recorded model replies, real queries)

```
318 runs of 9 batches replayed: {'same': 318}
```

## 32. A third question set by a second writer (24 questions, a different assistant model, no sight of the agent or of the other sets): runs that reached the outcome

```
1 phase 1                                 52 of 72   per run: [15, 19, 18]   wrong: 17   needless refusals: 2   failed: 1
2 round 1 final                           53 of 72   per run: [19, 17, 17]   wrong: 13   needless refusals: 3   failed: 3
3 the shipped code, context layer off     55 of 72   per run: [18, 18, 19]   wrong: 13   needless refusals: 3   failed: 1
4 round 2 (shipped)                       63 of 72   per run: [21, 21, 21]   wrong: 6   needless refusals: 3   failed: 0
```

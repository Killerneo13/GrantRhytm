-- =====================================================================
-- 07_seed_reference.sql — справочные данные:
-- разделы, домены, 29 навыков Digital SAT и таблица перевода баллов.
-- =====================================================================
SET search_path TO sat, public;

INSERT INTO sections (code, name, sort_order) VALUES
    ('RW',   'Reading and Writing', 1),
    ('MATH', 'Math',                2);

-- exam_weight — примерная доля раздела, которую занимает домен на экзамене.
INSERT INTO domains (section_id, code, name, exam_weight, sort_order)
SELECT s.id, v.code, v.name, v.weight, v.sort_order
  FROM (VALUES
        ('RW',   'INI',  'Information and Ideas',              0.26, 1),
        ('RW',   'CAS',  'Craft and Structure',                0.28, 2),
        ('RW',   'EOI',  'Expression of Ideas',                0.20, 3),
        ('RW',   'SEC',  'Standard English Conventions',       0.26, 4),
        ('MATH', 'ALG',  'Algebra',                            0.35, 5),
        ('MATH', 'ADV',  'Advanced Math',                      0.35, 6),
        ('MATH', 'PSDA', 'Problem-Solving and Data Analysis',  0.15, 7),
        ('MATH', 'GEO',  'Geometry and Trigonometry',          0.15, 8)
       ) AS v(section_code, code, name, weight, sort_order)
  JOIN sections s ON s.code = v.section_code
 ORDER BY v.sort_order;

INSERT INTO skills (domain_id, code, name, description, sort_order)
SELECT d.id, v.code, v.name, v.description, v.sort_order
  FROM (VALUES
        -- Reading and Writing (10)
        ('INI', 'CID',   'Central Ideas and Details',
                'Identify the main idea of a text and the details that support it.', 1),
        ('INI', 'INF',   'Inferences',
                'Draw the most logical conclusion that a text supports.', 2),
        ('INI', 'COE',   'Command of Evidence',
                'Choose the quotation or data point that best supports a claim.', 3),
        ('CAS', 'WIC',   'Words in Context',
                'Pick the word or phrase that fits the meaning and tone of the context.', 4),
        ('CAS', 'TSP',   'Text Structure and Purpose',
                'Explain how a text is organised and why the author wrote a part of it.', 5),
        ('CAS', 'CTC',   'Cross-Text Connections',
                'Compare how two texts on the same topic relate to each other.', 6),
        ('EOI', 'SYN',   'Rhetorical Synthesis',
                'Use notes to write a sentence that achieves a specific goal.', 7),
        ('EOI', 'TRA',   'Transitions',
                'Choose the transition that shows the logical relationship between ideas.', 8),
        ('SEC', 'BOU',   'Boundaries',
                'Punctuate sentence boundaries correctly: periods, semicolons, colons, dashes, commas.', 9),
        ('SEC', 'FSS',   'Form, Structure, and Sense',
                'Apply agreement, verb tense, pronoun and modifier rules.', 10),
        -- Math: Algebra (5)
        ('ALG', 'LIN1',  'Linear equations in one variable',
                'Create and solve linear equations with one unknown.', 11),
        ('ALG', 'LINF',  'Linear functions',
                'Interpret slope, intercepts and values of linear functions.', 12),
        ('ALG', 'LIN2',  'Linear equations in two variables',
                'Work with equations such as ax + by = c and their graphs.', 13),
        ('ALG', 'SYS',   'Systems of two linear equations in two variables',
                'Solve systems and interpret their solutions.', 14),
        ('ALG', 'INEQ',  'Linear inequalities in one or two variables',
                'Create, solve and interpret linear inequalities.', 15),
        -- Math: Advanced Math (3)
        ('ADV', 'NLF',   'Nonlinear functions',
                'Quadratic, exponential and other nonlinear functions and their graphs.', 16),
        ('ADV', 'NLEQ',  'Nonlinear equations in one variable and systems of equations in two variables',
                'Solve quadratic, radical and rational equations and nonlinear systems.', 17),
        ('ADV', 'EQEX',  'Equivalent expressions',
                'Rewrite expressions by factoring, expanding and using exponent rules.', 18),
        -- Math: Problem-Solving and Data Analysis (7)
        ('PSDA', 'RATIO', 'Ratios, rates, proportional relationships, and units',
                'Solve problems with ratios, rates, proportions and unit conversion.', 19),
        ('PSDA', 'PCT',   'Percentages',
                'Percent of a quantity, percent change and repeated percent change.', 20),
        ('PSDA', 'DATA1', 'One-variable data: distributions and measures of center and spread',
                'Mean, median, range and standard deviation of a data set.', 21),
        ('PSDA', 'DATA2', 'Two-variable data: models and scatterplots',
                'Lines of best fit, linear and exponential models from data.', 22),
        ('PSDA', 'PROB',  'Probability and conditional probability',
                'Compute probabilities, including from two-way tables.', 23),
        ('PSDA', 'INFER', 'Inference from sample statistics and margin of error',
                'Generalise from a random sample and interpret margin of error.', 24),
        ('PSDA', 'CLAIM', 'Evaluating statistical claims: observational studies and experiments',
                'Decide what conclusions a study design supports.', 25),
        -- Math: Geometry and Trigonometry (4)
        ('GEO', 'AREA',  'Area and volume',
                'Area, surface area and volume of figures and solids.', 26),
        ('GEO', 'LAT',   'Lines, angles, and triangles',
                'Angle relationships, similar triangles and the triangle sum.', 27),
        ('GEO', 'TRIG',  'Right triangles and trigonometry',
                'Pythagorean theorem, special right triangles, sine, cosine, tangent.', 28),
        ('GEO', 'CIRC',  'Circles',
                'Arc length, sectors, radians and equations of circles.', 29)
       ) AS v(domain_code, code, name, description, sort_order)
  JOIN domains d ON d.code = v.domain_code
 ORDER BY v.sort_order;

-- ---------------------------------------------------------------------
-- Таблица перевода «% правильных → балл раздела».
-- ПРИБЛИЗИТЕЛЬНАЯ ОЦЕНКА, НЕ ОФИЦИАЛЬНАЯ ШКАЛА COLLEGE BOARD.
--   harder: score = 200 + 600 · p^0.85   (p = доля от 0 до 1, потолок 800)
--   easier: score = 200 + 440 · p        (потолок 640: нижняя ветка
--                                         не даёт высоких баллов)
-- Результат округляется до 10. Обе функции монотонно растут,
-- а harder ≥ easier при любом p.
-- generate_series(0, 100) даёт 101 строку на каждую пару (раздел, вариант).
-- ---------------------------------------------------------------------
INSERT INTO score_conversion (section_id, module2_variant, percent_correct, scaled_score)
SELECT s.id,
       v.variant,
       p.pct,
       (round((200 + v.span * power(p.pct / 100.0, v.exponent)) / 10.0) * 10)::smallint
  FROM sections s
 CROSS JOIN (VALUES ('easier'::module_variant, 440, 1.00),
                    ('harder'::module_variant, 600, 0.85)) AS v(variant, span, exponent)
 CROSS JOIN generate_series(0, 100) AS p(pct)
 ORDER BY s.id, v.variant, p.pct;

# Prompt of plan 46

> Can you check and optimize the test running, in particular for your own testing (less so the CI, that should remain plain and straightforward). See plan 39 todos? @docs/plans/todo.md
> > Use the measured needs of the tests (tests/resources.json) to run the parts that fit side by side. In one trial with a single file, one thread for OpenBLAS and two to four for OpenCV saved about 30 % of the processor time at the same duration (OPENBLAS_NUM_THREADS, OPENCV_FOR_THREADS_NUM); files that use many cores, such as test_icons.py, are not tried.
>
> This could maybe really help with iterating but should be kept current and be known for new sessions if relevant.
> Note that currently plan44 is doing training/testing, so be careful of load.

Answers to questions: extend `run_tests.py` itself; browser checks only on request; work in the main directory.

Comments on the plan:

- On `OPENBLAS_NUM_THREADS=1`: "I'm not sure if we also need to test and verify if there are more than 1 threads to cover all cases. Extra tests?"
- On *not run*: "this can hopefully then be schedule to run when ressources are available, so it should be machine parsable and resumable"

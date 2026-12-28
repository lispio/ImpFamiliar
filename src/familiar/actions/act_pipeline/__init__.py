# SPDX-License-Identifier: Apache-2.0
"""The pipelines of the project configuration (familiar.project.pipeline): their list, a new one, what one would run
on which boards, and running it.

A run asks once, before its first step: with the whole list, the boards that are missing, and what happens to the ones
that are not. Then the steps go one after another; the first that does not end well ends the pipeline.

What is parallel in a step (its boards, the steps of its group) works at once, each in a thread with a Ui of its own
(Ui.part). One that fails does not stop the others: a flash that is cut off may leave a board without its program.

The modules: listing (the list, the details, a new pipeline), planning (what one would run on which boards, the dry
run) and execution (running it). Each has its functions for the views (lines, summary, ...)."""

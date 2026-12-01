.. currentmodule:: src

****************
API Reference
****************

The following section outlines the Subclasses contained in the Utils library and their respective methods.

.. _ext_commands_api_bot:

***********************
Main Library Subclasses
***********************

Bot Subclasses
===============

BotU
-------

.. attributetable:: src.kens_utils.bot.BotU

.. autoclass:: src.kens_utils.bot.BotU
    :members:
    :exclude-members: before_identify_hook
    :show-inheritance:

Context Subclasses
====================

ContextU
-------------

.. attributetable:: src.kens_utils.context.ContextU

.. autoclass:: src.kens_utils.context.ContextU
    :members:
    :exclude-members: after_invoke, before_invoke, check, check_once, command, event, group, hybrid_command, hybrid_group, listen
    :show-inheritance:

.. note::
    The following subclasses are used to represent the context of a command/event in a specific environment (e.g. Guild, DM).
    No code changes are made, only changes related to typing.

GuildContextU
-----------------

.. attributetable:: src.kens_utils.context.GuildContextU

.. autoclass:: src.kens_utils.context.GuildContextU
    :members:
    :exclude-members: after_invoke, before_invoke, check, check_once, command, event, group, hybrid_command, hybrid_group, listen
    :show-inheritance:

DMContextU
----------------

.. attributetable:: src.kens_utils.context.DMContextU

.. autoclass:: src.kens_utils.context.DMContextU
    :members:
    :exclude-members: after_invoke, before_invoke, check, check_once, command, event, group, hybrid_command, hybrid_group, listen
    :show-inheritance:

Cog Subclasses
================

CogU
-------

.. attributetable:: src.kens_utils.cog.CogU

.. autoclass:: src.kens_utils.cog.CogU
    :members: _get, _post, _put, _patch, _delete,  get_command_mention
    
    :show-inheritance:

Command Subclasses
====================

CommandU
--------------

.. attributetable:: src.kens_utils.command.CommandU

.. autoclass:: src.kens_utils.command.CommandU
    :members:
    :exclude-members: invoke
    :show-inheritance:

GroupU
----------

.. attributetable:: src.kens_utils.command.GroupU

.. autoclass:: src.kens_utils.command.GroupU
    :members:
    :exclude-members: invoke
    :show-inheritance:

HybridCommandU
---------------------

.. attributetable:: src.kens_utils.command.HybridCommandU

.. autoclass:: src.kens_utils.command.HybridCommandU
    :members:
    :exclude-members: invoke
    :show-inheritance:

HybridGroupU
------------------

.. attributetable:: src.kens_utils.command.HybridGroupU

.. autoclass:: src.kens_utils.command.HybridGroupU
    :members:
    :exclude-members: invoke
    :show-inheritance:

Converter Subclasses
=====================

MemberID
--------------

.. attributetable:: src.kens_utils.converters.MemberID

.. autoclass:: src.kens_utils.converters.MemberID
    :members:
    :exclude-members: convert
    :show-inheritance:

BannedMember
-------------------

.. attributetable:: src.kens_utils.converters.BannedMember

.. autoclass:: src.kens_utils.converters.BannedMember
    :members:
    :exclude-members: convert
    :show-inheritance:

EmojiConverter
-------------------

.. attributetable:: src.kens_utils.converters.EmojiConverter

.. autoclass:: src.kens_utils.converters.EmojiConverter
    :members:
    :exclude-members: convert
    :show-inheritance:

Custom Enums
==============

RequestType
----------------

This isn't perfect, but has the types of Request used in this library.

.. class:: src.kens_utils.enums.RequestType

    Specifies the type of web request.

    .. attribute:: GET

        Represents a GET request.
    
    .. attribute:: POST
            
        Represents a POST request.
    
    .. attribute:: PUT
                
        Represents a PUT request.

    .. attribute:: PATCH
     
        Represents a PATCH request.

    .. attribute:: DELETE

        Represents a DELETE request.    

    .. automethod:: src.kens_utils.enums.RequestType.get_method_callable

IntegrationType
--------------------

.. attributetable:: src.kens_utils.enums.IntegrationType

.. class:: src.kens_utils.enums.IntegrationType

    Specifies the type of integration.

    This class has the __int__ method defined to convert the IntegrationType to an integer.

    .. attribute:: guild

        Represents a Guild integration type. Represented by a ``0``.
    
    .. attribute:: user

        Represents a User integration. Represented by a ``1``.
    

Paginators
============

Special thanks to the following original code author for the Paginator classes:\n
-> @soheab on Discord (150665783268212746)

All additional modifications and improvements are made by the author of this library, `Ken-Miles <https://github.com/Ken-Miles>`_.

Classes
-----------

BaseButtonPaginator
^^^^^^^^^^^^^^^^^^^^

.. autoclass:: src.kens_utils.paginatorv1.BaseButtonPaginator
    :members:

ButtonPaginator
^^^^^^^^^^^^^^^^

.. autoclass:: src.kens_utils.paginatorv1.ButtonPaginator
    :members:

FiveButtonPaginator
^^^^^^^^^^^^^^^^^^^^
.. autoclass:: src.kens_utils.paginatorv1.FiveButtonPaginator
    :members:
    :show-inheritance:

Methods
-----------

generate_pages
^^^^^^^^^^^^^^^^
.. automethod:: src.kens_utils.paginatorv1.generate_pages

create_paginator
^^^^^^^^^^^^^^^^
.. automethod:: src.kens_utils.paginatorv1.create_paginator

Modals and Buttons
-----------------------

GoToPageModal
^^^^^^^^^^^^^^^^
.. autoclass:: src.kens_utils.paginatorv1.GoToPageModal
    :members:
    :show-inheritance:

GoToPageButton
^^^^^^^^^^^^^^^^
.. autoclass:: src.kens_utils.paginatorv1.GoToPageButton
    :members:
    :show-inheritance:

***************
Other Utilities
***************

Embed-related methods
=======================

.. automethod:: src.kens_utils.methods.makeembed

.. automethod:: src.kens_utils.methods.makeembed_bot

.. automethod:: src.kens_utils.methods.makeembed_failedaction

.. automethod:: src.kens_utils.methods.makeembed_successfulaction

.. automethod:: src.kens_utils.methods.makeembed_partialaction

.. automethod:: src.kens_utils.methods.make_footer

Components V2 layout methods
=============================

.. automethod:: src.kens_utils.viewsv2.makelayout_bot

.. automethod:: src.kens_utils.viewsv2.section_or_text

.. automethod:: src.kens_utils.viewsv2.link_row

Formatting methods
====================

dctimestamp
----------------------
.. automethod:: src.kens_utils.methods.dctimestamp

dchyperlink
---------------
.. automethod:: src.kens_utils.methods.dchyperlink

create_codeblock
----------------------
.. automethod:: src.kens_utils.methods.create_codeblock

Autocomplete methods
=======================

generic_autocomplete
--------------------------
.. automethod:: src.kens_utils.methods.generic_autocomplete

Miscellaneous
============================

merge_permissions
----------------------
.. automethod:: src.kens_utils.methods.merge_permissions

generate_transaction_id
------------------------------
.. automethod:: src.kens_utils.methods.generate_transaction_id

oauth_url
-------------
.. automethod:: src.kens_utils.methods.oauth_url

get_max_file_upload_limit
--------------------------------
.. automethod:: src.kens_utils.methods.get_max_file_upload_limit

formatstat
----------------------
.. automethod:: src.kens_utils.methods.formatstat
